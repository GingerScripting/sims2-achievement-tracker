# Sims2Backup.app

A minimal app bundle wrapping [`../sims2_backup.sh`](../sims2_backup.sh), so the
daily backup LaunchAgent has its own code-signing identity.

## Why this exists

The agent ran as `/bin/zsh <script>` and failed silently from 2026-07-12 onward.
Two separate TCC (privacy) walls were involved:

1. The script lived in `~/Documents`, which a background LaunchAgent cannot read
   — `zsh: can't open input file`, exit status 78. Moving it out fixed that.
2. The backup *source* is an app container under `~/Library/Containers`, which
   is also protected — `rsync: Operation not permitted`, exit status 23.

Running the job from a signed bundle resolved the second one. Note honestly that
the exact mechanism is not fully understood: no Full Disk Access grant was
required in testing on macOS 26, where the same rsync against the same path had
failed moments earlier under a bare interpreter.

If a future OS release does start denying it, the error lands in
`agent-stderr.log` next to the app, and the fix is adding **this bundle** to
System Settings → Privacy & Security → Full Disk Access — one contained entry,
rather than blanket access for every shell script on the machine.

## Design

`main.c` resolves its own bundle path and runs the script as a **child** process
rather than `exec`ing it, so the signed bundle stays the responsible process for
TCC and any grant applies to the work the script does.

`LSBackgroundOnly` keeps it out of the Dock.

## Build

```sh
./make_app.sh                 # installs to ~/Library/Application Support/Sims2Backups
./make_app.sh /some/other/dir
```

The build is ad-hoc signed with a fixed identifier so the CDHash stays stable
across rebuilds. The compiled binary and `_CodeSignature` are not committed —
build them from source.

## Verify

```sh
launchctl list | grep sims2backup      # second column is the last exit status
tail ~/Library/Application\ Support/Sims2Backups/Backups/backup.log
```
