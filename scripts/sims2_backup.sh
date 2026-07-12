#!/bin/zsh
# Snapshot The Sims 2 neighborhood saves using rsync hard-link snapshots.
# Each run creates Backups/<timestamp>/ where unchanged files are hard links
# into the previous snapshot (near-zero extra disk). Keeps the newest
# $KEEP snapshots. Run manually or via org.gingerscripting.sims2backup.

set -euo pipefail

SRC="$HOME/Library/Containers/com.aspyr.sims2.appstore/Data/Library/Application Support/Aspyr/The Sims 2/Neighborhoods"
DEST_ROOT="$HOME/Documents/Sims 2 Backups"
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
