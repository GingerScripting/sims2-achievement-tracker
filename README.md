# Sims 2 Achievement Tracker

Generates `RebeccaAchievementTracker.package` — three in-game wall plaques
(Achievements, Lifetime Wants, Custom LTWs) that track completion
neighborhood-wide in The Sims 2. Done-state lives as inventory tokens on an
"anchor" Sim (chosen via the Initialize Tracker menu action), so every
household sees the same checklist.

## Layout

- `make_tracker.py` — reads the Achievement Tracker / Lifetime Wants CSV
  exports from `~/Documents/The Sims 2/` and generates the package
- `make_minimal_clone.py` — donor-reclone diagnostic (packaging vs content)
- `scripts/sims2_backup.sh` — daily neighborhood snapshot script, run by the
  `org.gingerscripting.sims2backup` LaunchAgent
- `donors/` (gitignored) — third-party donor packages the generator clones
  resources from; not redistributable
- Generated `.package` files are gitignored for the same reason

## Dependencies

The DBPF/BHAV format libraries (`s2parser`, `s2writer`, `s2object`) come from
the [sims2parser](https://github.com/GingerScripting/sims2parser) checkout,
located via `SIMS2PARSER_DIR` (default: `~/Documents/sims_2_project`).

## Build & install

```
python3 make_tracker.py
cp RebeccaAchievementTracker.package \
  "$HOME/Library/Containers/com.aspyr.sims2.appstore/Data/Library/Application Support/Aspyr/The Sims 2/Downloads/"
```
