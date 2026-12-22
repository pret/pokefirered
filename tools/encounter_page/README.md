# encounter_page

Builds a single, self-contained HTML page showing every map's wild encounter table for FireRed and LeafGreen. Each Pokémon's level range and chance are listed per method (grass/cave, surfing, Rock Smash, Old/Good/Super Rod) and tagged Kanto, Johto or Hoenn. The page has a version toggle, area-type filters and search by map or species.

## Usage

```sh
python3 tools/encounter_page/encounter_page.py                  # run from repo root, writes ./encounter_tables.html
python3 tools/encounter_page/encounter_page.py -o /tmp/enc.html # choose output location
python3 tools/encounter_page/encounter_page.py --repo ~/repos/pokefirered --label "dev @ 401fa15"
python3 tools/encounter_page/encounter_page.py --static -o share.html   # no-JS copy for sharing
```

| Option | Default | Meaning |
| --- | --- | --- |
| `--repo PATH` | current directory | pokefirered repo root |
| `-o`, `--output PATH` | `./encounter_tables.html` | where to write the page (parent folders are created) |
| `--label TEXT` | `<branch> @ <short hash>` from git | source line shown in the page header |
| `--static` | off | write every table into the HTML with no JavaScript, for sharing or for viewers that don't run JS (e.g. Android's HTML Viewer). Shows both versions in turn, with jump links instead of search and filters. About 4–5× larger. |

Requires Python 3.9+, standard library only. Git is optional; it's used only for the default label, which also flags uncommitted edits to the encounter JSON.

## Inputs

- `src/data/wild_encounters.json`: tables and slot rates
- `include/constants/species.h`: species numbers, used for the Kanto/Johto/Hoenn tags
- `src/data/text/species_names.h`: display names

## Notes

- Chance is the sum of a species' slot rates within one method, so each method (and each rod) totals 100%. The level range is the min–max across that species' slots.
- The map name and area type come from each table's `base_label`, e.g. `sMtMoonB1F_FireRed` → "Mt. Moon B1F" under "Caves & dungeons".
- The script is not part of the build. `make_tools.mk` only builds the tools named in `TOOL_NAMES`.
