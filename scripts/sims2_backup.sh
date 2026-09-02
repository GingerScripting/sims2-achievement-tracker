#!/bin/zsh
# Snapshot The Sims 2 neighborhood saves using rsync hard-link snapshots.
# Each run creates Backups/<timestamp>/ where unchanged files are hard links
# into the previous snapshot (near-zero extra disk). Keeps the newest
# $KEEP snapshots. Run manually or via org.gingerscripting.sims2backup.
#
# DEST_ROOT lives outside ~/Documents deliberately. A LaunchAgent has no TCC
# access to Documents, so both this script and its destination were silently
# unreadable there — the agent failed every run from 2026-07-12 onward with
# 'can't open input file'. Override with SIMS2_BACKUP_DEST.

set -euo pipefail

# A LaunchAgent inherits a soft file-descriptor limit of 256. rsync with
# --link-dest over ~3,900 files blows straight through that and dies partway
# with 'Too many open files', leaving a silently incomplete snapshot whose
# unchanged files are stale hard links into the previous one. The hard limit
# is unlimited, so raise the soft limit here.
ulimit -n 8192 2>/dev/null || true

SRC="$HOME/Library/Containers/com.aspyr.sims2.appstore/Data/Library/Application Support/Aspyr/The Sims 2/Neighborhoods"
DEST_ROOT="${SIMS2_BACKUP_DEST:-$HOME/Library/Application Support/Sims2Backups/Backups}"
KEEP=10
LOG="$DEST_ROOT/backup.log"

mkdir -p "$DEST_ROOT"
STAMP="$(date +%Y-%m-%d_%H%M%S)"
DEST="$DEST_ROOT/$STAMP"

if [[ ! -d "$SRC" ]]; then
    echo "$(date '+%F %T') ERROR: source not found: $SRC" >> "$LOG"
    exit 1
fi

snapshots() {
    find "$DEST_ROOT" -maxdepth 1 -type d -name '20*' | sort
}

# newest existing snapshot for --link-dest
LAST="$(snapshots | tail -1)"

if [[ -n "$LAST" && -d "$LAST" ]]; then
    rsync -a --delete --link-dest="$LAST" "$SRC/" "$DEST/"
else
    rsync -a "$SRC/" "$DEST/"
fi

# prune: keep newest $KEEP
COUNT=$(snapshots | wc -l | tr -d ' ')
if (( COUNT > KEEP )); then
    snapshots | head -n $(( COUNT - KEEP )) | while read -r old; do
        rm -rf "$old"
        echo "$(date '+%F %T') pruned $old" >> "$LOG"
    done
fi

SIZE=$(du -sh "$DEST" | cut -f1)
echo "$(date '+%F %T') snapshot $STAMP done ($SIZE apparent)" >> "$LOG"
