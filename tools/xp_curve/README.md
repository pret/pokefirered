# xp_curve

Generates a self-contained, interactive HTML report of the experience available from every trainer battle in the game, grouped into gym-to-gym segments. Use it to compare pacing between branches (e.g. vanilla `master` vs. `dev`) when changing trainer parties, gym leaders or wild encounters.

The script uses only the Python 3 standard library. The page has no network dependencies.

## Usage

Run from the repo root (`--repo` defaults to the current directory):

```
python3 tools/xp_curve/xp_curve_report.py --out xp-difficulty-curves/dev_xp.html --title "dev"
```

| Option | Default | Purpose |
|---|---|---|
| `--repo PATH` | `.` | pokefirered checkout to read (uses the working tree of whatever branch is checked out) |
| `--out PATH` | `xp_curve.html` | output HTML path/filename; parent folders are created |
| `--title TEXT` | branch name | page title |
| `--json PATH` | off | also dump the computed data as JSON (handy for diffing branches) |

The page header records the branch, the commit, and whether the working tree had uncommitted changes.

## What it reads

- `src/data/trainers.h`, `src/data/trainer_parties.h`: parties and levels
- `data/maps/*/scripts.inc`, `data/scripts/trainers.inc`, `data/maps/*/map.json`: which map each trainer is on (non-rematch `trainerbattle_*` only)
- `src/data/pokemon/species_info.h`: `expYield`
- `src/data/wild_encounters.json`: FireRed land/surf tables, used for the per-area wild exp reference
- `src/data/text/species_names.h`, `trainer_class_names.h`: display names

## Model

- Exp per KO matches `getexp` in `src/battle_script_commands.c`: `expYield * level / 7`, then `* 150 / 100` for trainer battles. There's no Lucky Egg, no traded-mon bonus and no Exp. Share.
- All exp goes into one pool, split evenly across the party. The page has controls for party size, growth rate, start level, player starter (which sets the rival teams), the Sevii 1–3 trip, and wild KOs per area.
- Growth tables mirror `experience_tables.h`. **If you change that file, update `growth_tables()` in the script to match.**

## Editing the progression

The `SEGMENTS` list at the top of the script defines the segments and areas. A segment runs from one gym leader (included) to the next (not included). Each area maps to map folders (globs allowed) with optional `only`/`exclude` regexes on trainer constants. `EXCLUDE` lists trainers that are deliberately not counted (rematches, postgame).

When you add a trainer on a map that no area claims, the script prints a warning and the page marks that trainer in red under "Trainers not counted". Add the map to an area to count it.
