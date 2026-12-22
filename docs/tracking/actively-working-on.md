# Actively Working On

Items with implementation started but not yet fully tested/closed. Remove once verified done; move back to planned-features.md if paused with no code changes yet, or keep here if partially implemented.

Format per entry:
```
## [AW-N] Title
- Source: PF-N / BR-N / ad-hoc
- Status: In progress / Blocked / Needs testing
- Context: summary of changes made so far
- Remaining: what's left before this can be closed out
- Last updated: YYYY-MM-DD
```

---

## [AW-1] Physical/Special split by move
- Source: PF-4
- Status: Needs testing (fixes merged to dev, builds)
- Context: `u8 split` added to `struct BattleMove` (include/pokemon.h:249) with `MOVE_SPLIT` / `IS_MOVE_PHYSICAL` / `IS_MOVE_SPECIAL` / `IS_MOVE_STATUS` macros (:428-432). Call sites switched from type to split: `CalculateBaseDamage` type-boost items and atk/def selection (src/pokemon.c:2454, 2508, 2599), Hustle (src/battle_script_commands.c:1073), Counter/Mirror Coat damage tracking (:1825, :1840). Hidden Power = special. Commit f603969. Categories for all 356 moves were checked against modern games: all match except the two fixed below.
  - Branch `battle-damage-split-fixes` (off dev 95f0ff6), 6 commits 9e44353..f3c7fc7, fast-forward merged into dev 2026-12-20. ROM builds with them.
    1. Water Spout + Psycho Boost `.split = MOVE_SPLIT_SPECIAL` (they were defaulting to physical).
    2. Thick Fat halves `attack` as well as `spAttack` (src/pokemon.c `CalculateBaseDamage`), so physical Fire/Ice moves are covered.
    3. `MOVEEND_DEFROST` uses `TARGET_TURN_DAMAGED` instead of `specialDmg`, so physical Fire moves thaw the target.
    4. Removed `IS_TYPE_PHYSICAL` / `IS_TYPE_SPECIAL` (battle.h) and the now-redundant `MOVE_PAIN_SPLIT` guard in `Cmd_datahpupdate`.
    5. New AI cmd 0x5E `get_move_split_from_result`. Used by Defense Up, Sp. Def Up, Counter and Mirror Coat on the target's last move.
    6. New AI cmd 0x5F `if_has_move_with_split` (target side reads BATTLE_HISTORY). Replaces target-type guesses in Attack Down, Sp. Atk Down, Light Screen, Reflect, Counter and Mirror Coat. All AI type lists removed.
- Remaining:
  - Decided 2026-12-20: keep commit 6. It accepts that, before the target uses a damaging move (and after each switch-in, since history clears), these checks take the random branch. Possible future tweak: fall back to comparing the target's Atk and Sp. Atk while there's no history.
  - Playtest: reclassified moves (Bite, Shadow Ball, Hyper Beam, etc.), Counter/Mirror Coat against reclassified moves, Thick Fat vs Fire Punch, Fire Punch on a frozen target, Water Spout/Psycho Boost damage, AI choosing Reflect/Light Screen/Counter/Mirror Coat.
  - Move category display split out to PF-16.
- Last updated: 2026-12-20

## [AW-2] Friendship bar on summary screen
- Source: PF-12
- Status: Needs testing
- Context: Friendship bar sprites created beside the EXP bar (`CreateFriendBarObjs`, src/pokemon_summary_screen.c:2346). `UpdateFriendBarObjs` (:4470) maps 0-255 across 6 fill tiles at 43 pts/tile. Commits d64fbd5, 2f29d08 ("Friendship tweaks").
- Remaining:
  - Nit: because 43 x 6 = 258 > 255, max friendship (255) renders as 5 full tiles plus a partial and never shows a full bar. Fix: use `pointsPerTile = 255 / 6` and clamp, or special-case max friendship.
  - Remove the stale `// ADD:` comment at :2345.
  - Playtest at 0 / mid / 255 friendship and on eggs.
- Last updated: 2026-12-20

## [AW-3] Level-up learnset revision (original 252)
- Source: PF-8
- Status: Needs testing (balance playtest)
- Context: Learnsets revised for the original 252 species (commit 7fe1b1c). Base stats tweaked in the same period (333c6c7).
- Remaining: Balance pass through playtesting. Hoenn species learnsets not yet covered by this pass; decide whether they're in scope. PF-9 (TM learnsets) is still open.
- Last updated: 2026-12-20

## [AW-4] XP on capture (optional setting)
- Source: ad-hoc (interacts with PF-6)
- Status: Needs testing; intro prompt blocked
- Context: `FLAG_SYS_EXP_ON_CATCH` (include/constants/flags.h:1376), mirrored into `expOnCatch` (include/battle.h:524). The capture script awards XP when the setting is on (data/battle_scripts_2.s:79-82). A GBA Kid NPC in Oak's Lab toggles the setting (data/maps/PalletTown_ProfessorOaksLab/scripts.inc:1520-1530). Default is off. Commits on the experience-on-capture branch were merged, then fixed in 80353df.
- Remaining:
  - The intro Yes/No prompt is commented out in src/oak_speech.c:~1600-1655 ("flagset does not work here"). Likely cause: new-game init clears flags after the Oak speech. Either set the flag after save init, or drop the intro prompt and keep the GBA Kid as the only toggle.
  - Delete the dead commented-out code if the intro option is dropped.
- Last updated: 2026-12-20

## [AW-5] Rival cast: first appearances + canon rival rework
- Source: SL-1
- Status: In progress
- Context:
  - New trainers (include/constants/opponents.h:767-769, src/data/trainers.h:~7666-7695): `TRAINER_BRITTANY_EARLY` (Viridian Forest, commit f33f37b), `TRAINER_NICK_CERULEAN` (suspicious music, Brendan pic, c076161), `TRAINER_MT_MOON_BEN` (Challenger class, custom moves, setup AI, a67a6a9/c559f23).
  - Canon rival: victory text added, and battles reworked through SS Anne with per-starter variants for the 6 new starters (IDs 743-766, commit 9dbedae).
- Remaining:
  - Jer and Yang have no trainers yet.
  - Canon rival variants for Pokémon Tower, Silph, Route 22 (late), Champion, and Champion rematch are still needed.
  - CAPACITY RISK: `NUM_TRAINERS` = 770 vs `MAX_TRAINERS_COUNT` = 800 (opponents.h). Trainer flags are fixed at 0x500-0x7FF (flags.h:1319-1324), so the count can't grow without moving `SYS_FLAGS`. The remaining rival encounters × 6 new starters = 30 IDs, which is exactly the headroom left, with nothing spare for Brittany/Jer/Nick/Ben/Yang rematches. Decide on an approach before adding more trainers (e.g. one trainer ID per rival encounter with a party chosen at runtime by starter, or relocating the flag block).
- Last updated: 2026-12-20

## [AW-6] Gym challenge rules
- Source: ad-hoc (related to PF-6 level caps)
- Status: Needs testing
- Context (from commit messages; scripts not reviewed line-by-line): party size limit enforced in gym leader battles (821caf0), 2 TMs awarded per gym win (e514533), League Officials in Vermilion & Celadon (face3e4), blocker preventing exit mid-gym-challenge (d0b09ad), weather effects in some gyms (2103aab). Gym leaders + Giovanni and the Elite 4 revised (gym-leaders branch).
- Remaining: Document the rule set (party size per gym, which TMs, what the officials do) so PF-6 Hard Mode can build on it. Playtest each gym. Gym weather: the Viridian drought hang (BG-2) is closed with Viridian Gym set to `WEATHER_NONE`, and harsh-sun gyms are PF-17.
- Last updated: 2026-12-20

## [AW-7] Early-game progression & content rebalance
- Source: ad-hoc
- Status: In progress (early game through Cerulean/Celadon)
- Context: All starters added (Johto + Hoenn, dee3286). Encounter tables revised through Pokémon Tower / Power Plant (encounter-tables branch). Wild held items added to rare encounter slots (333c6c7). Early game reworked through Cerulean (0746497), with XP/difficulty curves (e1950aa, 8b095e5). Mt Moon Rockets/fossils changed (c559f23, 7b7bb21). Mart offerings, Celadon Dept, and Game Corner tweaked (be89eac, 013ca14). Map collision fixes in Viridian Forest, Mt Moon, and others (0da8512, 3c006ca).
- Remaining: Extend the difficulty curve and rework past Cerulean. Playtest the Mt Moon fossil fix.
- Last updated: 2026-12-20

## [AW-8] QoL batch
- Source: ad-hoc
- Status: Needs testing
- Context: Trade evolutions modified (5bf7cad). CUT trees removed from all maps (662238d), which de-emphasises HMs and fits the PF-3 Lantern direction. Oak gives 15 Poké Balls at start (211439a). Faster Nurse Joy (e20e6f8 + fix in 80353df). Johto Pokédex enabled at start (123d79e). Default player/rival name choices in the intro (401fa15).
- Remaining: Playtest. Decide whether the Cut HM/TM keeps any purpose now that trees are gone.
- Last updated: 2026-12-20

## [AW-9] Pre-release cleanup (test scaffolding)
- Source: ad-hoc
- Status: Open — must close before any release build
- Context: `{ ITEM_RARE_CANDY, 99 }` in `gNewGamePCItems` (src/player_pc.c:102, `/*TODO remove after testing*/`, commit e8cac55). Untracked `memoryUsageStats.txt` in the repo root.
- Remaining: Remove the Rare Candies (or put them behind a debug build flag). Add `memoryUsageStats.txt` to .gitignore or delete it.
- Last updated: 2026-12-20
