# Planned Feature Backlog

Features with a clear enough objective to be implemented. Move here from brainstorming.md once scope is defined.

Format per entry:
```
## [PF-N] Title
- Objective: what this achieves, 1-2 sentences
- Priority: High / Med / Low
- Dependencies: other PF/AW items, systems touched
- Added: YYYY-MM-DD
```

---

## [PF-1] Mt Silver post-E4 area
- Objective: Add Mt Silver as a new explorable area unlocked after the Elite Four.
- Priority: Med
- Dependencies: Postgame progression flags
- Added: 2026-09-11

## [PF-2] Cerulean Cave rework
- Objective: Replace current 2-3 floor maze with a deeper multi-level cave, escalating wild Pokémon strength by depth, Flash required for deepest floors, underground water source (Mewtwo habitat justification), and a gated Mt Moon connection unlockable later in the game.
- Priority: Med
- Dependencies: PF-3 (Lantern item interacts with Flash gating — decide if Lantern bypasses this requirement or not)
- Added: 2026-09-11

## [PF-3] Lantern item (Flash alternative)
- Objective: New item providing Flash's lighting effect; fueled by Oil, consumed step-based like Repel (e.g. 300 steps per charge).
- Priority: Med
- Dependencies: PF-2 (must decide interaction with Cerulean Cave's Flash-gated floors)
- Added: 2026-09-11


## [PF-5] Character customization + female protagonist option
- Objective: Add character customization at new game start, including a female player character option.
- Priority: Med
- Dependencies: Overworld/battle sprite sets, intro sequence
- Added: 2026-09-11

## [PF-6] Hard Mode option
- Objective: Toggleable mode: no items in battle, Set battle style only, no XP from captures, level caps on gym leaders.
- Priority: Med
- Dependencies: AW-4 (XP on capture already exists as opt-in `FLAG_SYS_EXP_ON_CATCH`; Hard Mode should force it off and lock the GBA Kid toggle). AW-6 (gym challenge rules: the party-size limit already exists; level caps should layer onto the same gym-battle hook).
- Added: 2026-09-11

## [PF-7] Nuzlocke Mode
- Objective: Superset of Hard Mode (PF-6) — fainted Pokémon can't be healed/revived and must be released/boxed.
- Priority: Low
- Dependencies: PF-6
- Added: 2026-09-11


## [PF-9] Review/tweak TM learnsets
- Objective: Review and adjust which Pokémon learn which TMs.
- Priority: Med
- Dependencies: None
- Added: 2026-09-11

## [PF-10] Party leader follows overworld
- Objective: Lead party Pokémon follows the player outside its ball in the overworld.
- Priority: Low
- Dependencies: Overworld sprite/animation system
- Added: 2026-09-11

## [PF-11] Fighting Dojo rematch (other Hitmon)
- Objective: Add a rematch at the Fighting Dojo offering the Hitmon the player didn't originally choose.
- Priority: Low
- Dependencies: None
- Added: 2026-09-11


## [PF-13] Review/tweak/add abilities
- Objective: Audit current abilities, tweak as needed, add new ones.
- Priority: Med
- Dependencies: None
- Added: 2026-09-11

## [PF-14] Review items, add new hold items from later gens
- Objective: Audit item list; add newer-gen hold items (e.g. Black Sludge).
- Priority: Med
- Dependencies: None. Note: wild held items in rare encounter slots (AW-7) use existing items only; that is not this work.
- Added: 2026-09-11

## [PF-15] Trainer ID / trainer-flag capacity
- Objective: Free trainer-ID headroom before SL-1 grows further. 770/800 IDs used, and the remaining canon-rival variants consume the last 30 (see AW-5). Options: one trainer ID per rival encounter with the party selected at runtime by starter, or relocate the trainer-flag block (flags.h:1319-1324) at a saveblock cost.
- Priority: High (blocks remaining SL-1 trainers)
- Dependencies: AW-5, SL-1
- Added: 2026-12-20

## [PF-16] Show move category (physical/special/status) in UI
- Objective: Show each move's split, as modern games do, on the summary screen move details and in the battle move-selection window. Today no UI reads `.split` (pokemon_summary_screen.c, battle_controller_player.c).
- Priority: Low
- Dependencies: AW-1 (PF-4 split). Needs 3 category icons/graphics and a free spot in each layout.
- Added: 2026-12-20

## [PF-17] Make WEATHER_DROUGHT work as a harsh-sunlight map weather
- Objective: Any map set to `WEATHER_DROUGHT` looks bright and hot, with Emerald's pulsing brightness, and its battles start in harsh sunlight. First targets: Cinnabar Gym (currently `WEATHER_SUNNY`, which does nothing) and Viridian Gym (originally drought; see BG-2).
- Priority: Low (cosmetic and gym flavour; raise it if the gym designs depend on sun)
- Dependencies: BG-2 (Viridian Gym hang; closed 2026-12-21 by setting the gym to `WEATHER_NONE`, and this is the proper fix). AW-6 (gym weathers from 2103aab27; gym exit blockers, incl. `feat/gym-exit-blocking-officials-all-gyms`). Systems: src/field_weather.c, src/field_weather_effects.c, map headers.
- Spec (from the 2026-12-21 write-up; file:line refs taken from it, not re-checked here):
  - Already works: drought battles start in `B_WEATHER_SUN` (src/battle_util.c:1732) with "The sunlight is strong" (src/battle_message.c:1174). Drought is registered in the weather table (field_weather.c:81) with its fade-in (:413), its pulse state machine `DroughtStateInit`/`DroughtStateRun` (:919-962) and tinted-fade handling (:727, :795).
  - Missing (FireRed stripped the colour work):
    - `LoadDroughtWeatherPalette` is empty (field_weather.c:890-895). `loadDroughtPalsIndex` never reaches 32, so `Drought_Main` step 2 (field_weather_effects.c:237) loops forever. This is the BG-2 hang.
    - The negative colour-shift branch (drought tables) is empty (field_weather.c:488-492). The lookup-key macro is still defined (:14).
    - `ApplyDroughtGammaShiftWithBlend` (:551) skips the table lookup, so fades won't match the tint.
    - No drought colour tables exist: 6 stages (shift −1 to −6) × 4,096 entries × 2 B ≈ 48 KiB.
  - Plan:
    1. Port the drought colour tables from pokeemerald (confirm the symbol and file). They must stay `const` in ROM: ROM is at about 46%, EWRAM at 99.6%.
    2. Fill in the colour-shift branch at field_weather.c:488. Stage = −index − 1. Palettes whose colour-shift type is "none" (UI) copy through unchanged.
    3. Apply the same lookup in `ApplyDroughtGammaShiftWithBlend` before the blend.
    4. Restore `LoadDroughtWeatherPalette` (set both values to 32). Do this together with steps 2-3: on its own it stops the hang but gives a wrong or flat tint.
    5. Update the stale comment at include/constants/weather.h:16 ("unused and broken in overworld").
    6. Set Cinnabar Gym `WEATHER_SUNNY` → `WEATHER_DROUGHT`. Viridian Gym (now `WEATHER_NONE` after BG-2) is optional (your call).
  - Out of scope: the `StartDroughtWeatherBlend`/`UpdateDroughtBlend` flash task (field_weather_effects.c:264; Groudon cutscene). `WEATHER_SUNNY` itself, which is plain clear weather on 65 maps; changing it would put sun on every outdoor battle.
  - Acceptance criteria:
    - Entering by door, exit mat or warp loads without a hang, and the player has control.
    - The map, NPCs and player are tinted and pulse. Text boxes and menus are not tinted.
    - Fades (doors, battle start/end, whiteout) have no colour pops or untinted flashes.
    - Wild and trainer battles open with "The sunlight is strong", and sun applies: stronger Fire, weaker Water, one-turn Solar Beam, Chlorophyll.
    - Sprites that appear mid-map (field effects, NPCs coming into view) are tinted.
    - No save-format change, and EWRAM usage is unchanged.
    - The Viridian and Cinnabar gym exit blockers still work under the new weather.
- Added: 2026-12-21

## [PF-18] Make held evolution items obtainable before the post-game
- Objective: Let players find the items that BG-10 made usable (Metal Coat, Dragon Scale, Up-Grade, King's Rock) during the main story, from sources that fit each item.
- Priority: Med
- Dependencies: BG-10 (evolutions from the bag). AW-7 (wild held items, Celadon Dept. Store stock). Systems: src/data/pokemon/species_info.h, data/maps/CeladonCity_DepartmentStore_4F, a Silph Co. floor map, data/scripts/item_ball_scripts.inc, include/constants/flags.h.
- Spec (user, 2026-12-22):
  - Metal Coat: held by wild Magnemite and Magneton.
  - Dragon Scale: held by wild Seadra and Dratini (Seadra and Dratini were a "maybe").
  - Up-Grade: an item found in Silph Co.
  - Celadon Dept. Store: sells some of these items.
- Notes (verified in code):
  - Wild held items have two slots: `itemCommon` 50%, `itemRare` 5%; setting both to the same item makes it 100% (src/pokemon.c:6068). Magnemite, Seadra and Dratini have both slots empty. Magneton's rare slot already holds Magnet.
  - FireRed locations: Magnemite on Route 10, Rock Tunnel B1F and the Power Plant; Magneton in the Power Plant and Cerulean Cave; Seadra by fishing (Pallet Town, Routes 19-21, Cinnabar, Sevii Islands); Dratini by fishing in the Safari Zone.
  - Dept. Store 4F already sells the evolution stones (scripts.inc:29-34), so it is the natural counter.
  - Prices in src/data/items.json: King's Rock and Metal Coat 100, Dragon Scale and Up-Grade 2100. Raise the first two before selling them; most stones cost 2100.
  - A new Silph Co. item ball needs its own hide flag.
- Open decisions:
  - King's Rock source: not settled. Wild holders or the Dept. Store are both possible.
  - Which items the Dept. Store sells, and at what price.
  - Held-item rates (5% or 50%), and whether Metal Coat replaces Magneton's Magnet or takes its common slot.
  - Which Silph Co. floor gets the Up-Grade.
- Not covered: Deep Sea Tooth and Deep Sea Scale, because Clamperl cannot be obtained either.
- Added: 2026-12-22
