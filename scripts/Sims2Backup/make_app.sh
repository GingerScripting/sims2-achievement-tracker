#!/bin/bash
# Build and ad-hoc sign Sims2Backup.app.
#
# The bundle exists only to give the backup job its own TCC identity. Granting
# Full Disk Access to /bin/zsh would cover every shell script on the machine;
# granting it to this bundle covers exactly this job.
set -euo pipefail
cd "$(dirname "$0")"

DEST="${1:-$HOME/Library/Application Support/Sims2Backups}"
APP="$DEST/Sims2Backup.app"
SCRIPT="$(cd .. && pwd)/sims2_backup.sh"

[ -f "$SCRIPT" ] || { echo "missing $SCRIPT" >&2; exit 1; }

rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"

clang -O2 -Wall -Wextra -o "$APP/Contents/MacOS/Sims2Backup" main.c
cp Info.plist "$APP/Contents/Info.plist"
cp "$SCRIPT" "$APP/Contents/Resources/sims2_backup.sh"
chmod +x "$APP/Contents/Resources/sims2_backup.sh"

plutil -lint "$APP/Contents/Info.plist" >/dev/null

# A stable identifier keeps the CDHash steady across rebuilds, so a Full Disk
# Access grant (if one ever becomes necessary) survives them.
codesign --force --sign - --identifier org.gingerscripting.sims2backup.app "$APP"
codesign --verify --strict "$APP"

echo "built $APP"
echo "install the agent with:"
echo "  sed \"s|\\\$HOME|\$HOME|g\" org.gingerscripting.sims2backup.plist.template \\"
echo "    > ~/Library/LaunchAgents/org.gingerscripting.sims2backup.plist"
echo "  launchctl bootstrap gui/\$(id -u) ~/Library/LaunchAgents/org.gingerscripting.sims2backup.plist"
