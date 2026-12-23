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
- Context: `u8 split` added to `struct BattleMove` (include/pokemon.h:249) with `MOVE_SPLIT` / `IS_MOVE_PHYSICAL` / `IS_MOVE_SPECIAL` / `IS_MOVE_STATUS` macros (:428-432). Call sites switched from type to split: `CalculateBaseDamage` type-boost items and atk/def selection (src/pokemon.c:2454, 2511, 2602), Hustle (src/battle_script_commands.c:1074), Counter/Mirror Coat damage tracking (:1826, :1841). Hidden Power = special. Commit f603969. Categories for all 356 moves were checked against modern games: all match except the two fixed below.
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
- Last updated: 2026-12-22

## [AW-2] Friendship bar on summary screen
- Source: PF-12
- Status: Needs testing
- Context: Friendship bar sprites created beside the EXP bar (`CreateFriendBarObjs`, src/pokemon_summary_screen.c:2346). `UpdateFriendBarObjs` (:4469) maps 0-255 across 6 fill tiles at 43 pts/tile. Max friendship is special-cased to show a full bar (:4492, commit 4e5a1cbbd; verified in code, not seen in play). Commits d64fbd5, 2f29d08 ("Friendship tweaks"), 4e5a1cbbd.
- Remaining:
  - Remove the stale `// ADD:` comment at :2345.
  - Playtest at 0 / mid / 255 friendship and on eggs.
- Last updated: 2026-12-22

## [AW-3] Level-up learnset revision (original 252)
- Source: PF-8
- Status: Needs testing (balance playtest)
- Context: Learnsets revised for the original 252 species (commit 7fe1b1c). Base stats tweaked in the same period (333c6c7).
- Remaining: Balance pass through playtesting. Hoenn species learnsets not yet covered by this pass; decide whether they're in scope. PF-9 (TM learnsets) is still open.
- Last updated: 2026-12-20

## [AW-4] XP on capture (optional setting)
- Source: ad-hoc (interacts with PF-6)
- Status: Needs testing; intro prompt blocked
- Context: `FLAG_SYS_EXP_ON_CATCH` (include/constants/flags.h:1376), mirrored into `expOnCatch` (include/battle.h:537). The capture script awards XP when the setting is on (data/battle_scripts_2.s:79-82). A GBA Kid NPC in Oak's Lab toggles the setting (data/maps/PalletTown_ProfessorOaksLab/scripts.inc:1459-1484). Default is off. Commits on the experience-on-capture branch were merged, then fixed in 80353df.
- Remaining:
  - The intro Yes/No prompt is commented out in src/oak_speech.c:~1600-1655 ("flagset does not work here"). Likely cause: new-game init clears flags after the Oak speech. Either set the flag after save init, or drop the intro prompt and keep the GBA Kid as the only toggle.
  - Delete the dead commented-out code if the intro option is dropped.
- Last updated: 2026-12-22

## [AW-5] Rival cast: first appearances + canon rival rework
- Source: SL-1
- Status: In progress
- Context:
  - New trainers (include/constants/opponents.h:754-756, src/data/trainers.h:7426-7455): `TRAINER_BRITTANY_EARLY` (Viridian Forest, commit f33f37b), `TRAINER_NICK_CERULEAN` (suspicious music, Brendan pic, c076161), `TRAINER_MT_MOON_BEN` (Challenger class, custom moves, setup AI, c559f23).
  - Canon rival: victory text added, and battles reworked through SS Anne with per-starter variants for the 6 new starters (commit 9dbedae; since AW-10 these are parties in src/data/rival_parties.h, not trainer IDs).
- Remaining:
  - Jer and Yang have no trainers yet.
  - Canon rival variants for Pokémon Tower, Silph, Route 22 (late), Champion, and Champion rematch are still needed.
  - Trainer-ID capacity is resolved by AW-10: 54 IDs are free (746-799).
- Last updated: 2026-12-22

## [AW-6] Gym challenge rules
- Source: ad-hoc (related to PF-6 level caps)
- Status: Needs testing
- Context: gym leaders + Giovanni and the Elite 4 revised (gym-leaders branch). Rule set, verified in code:
  - Party limit: an official outside the gym refuses a party larger than the leader's own (`GetPartySizeLimit`, src/scrcmd.c:2268). Pewter 2, Cerulean 3, Vermilion 3, Celadon 4, Fuchsia 4, Saffron 4. He stops checking once the leader is beaten. Commits 821caf0, face3e4, fixed in 42d86d0b9, Fuchsia and Saffron added in b657f42bd (see BG-6). Cinnabar and Viridian have no official.
  - One attempt: a blocker on the exit mat keeps the player in until the leader is beaten, in all eight gyms (data/scripts/gym_exit_blocker.inc; d0b09ad, f3122883a, PR 2). Saffron Gym no longer allows Escape Rope or Dig.
  - Reward: two copies of the leader's TM (e514533). Brock TM39, Misty TM03, Lt. Surge TM34, Erika TM19, Koga TM06, Sabrina TM04, Blaine TM38, Giovanni TM26.
  - Weather (2103aab): Pewter sandstorm, Cerulean rain, Celadon shade, Fuchsia fog, Cinnabar `WEATHER_SUNNY` (no effect, see PF-17). None in the others.
- Remaining: Decide whether Cinnabar and Viridian should get an official too (their leaders have 4 and 5 Pokémon). Playtest each gym. Gym weather: the Viridian drought hang (BG-2) is closed with Viridian Gym set to `WEATHER_NONE`, and harsh-sun gyms are PF-17.
- Last updated: 2026-12-22

## [AW-7] Early-game progression & content rebalance
- Source: ad-hoc
- Status: In progress (early game through Koga)
- Context: All starters added (Johto + Hoenn, dee3286). Encounter tables revised through Pokémon Tower / Power Plant (encounter-tables branch). Wild held items added to rare encounter slots (333c6c7). Early game reworked through Cerulean (0746497), with XP/difficulty curves (cfd51db41, 8b095e5). Mt Moon Rockets/fossils changed (c559f23, 7b7bb21). Mart offerings, Celadon Dept, and Game Corner tweaked (be89eac, 013ca14). Map collision fixes in Viridian Forest, Mt Moon, and others (0da8512, 3c006ca). Wild grass tables: early routes adjusted (c3f27fec3), Routes 12-18 and 21 reworked (519942484, PR 4). BR-4 has the full inventory.
  - Lt. Surge to Erika (397ceb0b7): trainer levels raised and teams varied. de7747195 switches Surge and Erika to `ITEM_CUSTOM_MOVES` in trainers.h, without which the branch did not build.
  - Erika to Koga (branch `adjustments-to-early-game-curve`, dbe62b6a3 and the commit after it): all 96 trainers (98 parties) in the Rocket Hideout, Pokémon Tower (Kanto rival parties included), Routes 12-18 and the Fuchsia Gym changed in src/data/trainer_parties.h. Average ace per area went from L21-34 to L31-40, with fewer Pokémon per team and Johto species added. Teams still match the trainers' dialogue. Koga himself is unchanged.
  - Exp for that segment went from 144.6k to 162.9k (+13%). The xp_curve model puts a party of four at L41.7 before Koga (was L40.8).
  - Verified in play from three badge 4 saves (Cyndaquil, Squirtle, Bulbasaur): no losses, Koga beaten first try in 10-16 turns at an average of L41. The party's lead over the trainers' aces fell from +8 to +11 levels to about +2 to +4. The final build was replayed on the Hideout (B1F, B2F), Routes 12-18, the gym and Koga.
  - Vs. Seeker rematches unlocked on reaching Fuchsia (the commit after 41eff4f95): the 11 on Routes 12-18 that had become weaker than the first battle went from L27-33 to L36-41. Each is the trainer's new first party 3-4 levels higher, with most species evolved. Exp for one round of all 11 is about the same as before (27.0k to 27.4k). Verified in play: all 11 fought with the Vs. Seeker after Koga (party L42-45), no losses or faints.
  - Postgame Vs. Seeker rematches (the commit after 19dd6b182): the 10 parties of Robert, Susie (two), Lukas, Benny, Grace, Ruben, Camron, Corey and Jacob now use the species of their new first parties, evolved, at their old levels (L47-52). They have fewer Pokémon, so one round of all 10 gives 35.0k exp instead of 51.2k. Each was fought once in play with the champion flag set in the emulator and a L42-45 party (8 won, 2 lost). Difficulty against a real postgame party is not tested.
- Remaining: Extend the difficulty curve past Koga: Silph Co. trainers still average an ace of L29 and the Saffron Gym L34. Wild levels on Routes 12-18 (L18-29) are now well below the trainers. Playtest the Mt Moon fossil fix and the level balance of the new Route 12-18 and 21 tables.
- Last updated: 2026-12-23

## [AW-8] QoL batch
- Source: ad-hoc
- Status: Needs testing
- Context: Trade evolutions modified (5bf7cad). CUT trees removed from Kanto (662238d; the last three, in Celadon Gym, in f86f2135a), which de-emphasises HMs and fits the PF-3 Lantern direction. Oak gives 15 Poké Balls at start (211439a). Faster Nurse Joy (e20e6f8 + fix in 80353df). Johto Pokédex enabled at start (123d79e). Default player/rival name choices in the intro (401fa15).
- Remaining: Playtest. Seven CUT trees remain in the Sevii Islands (Two Island, Three Island, Bond Bridge x2, Five Island, Five Isle Meadow x2): decide whether to remove them too. Decide whether the Cut HM/TM keeps any purpose now that Kanto's trees are gone.
- Last updated: 2026-12-22

## [AW-9] Pre-release cleanup (test scaffolding)
- Source: ad-hoc
- Status: Open — must close before any release build
- Context: `{ ITEM_RARE_CANDY, 99 }` in `gNewGamePCItems` (src/player_pc.c:102, `/*TODO remove after testing*/`, commit e8cac55). Untracked `memoryUsageStats.txt` in the repo root.
- Remaining: Remove the Rare Candies (or put them behind a debug build flag). Add `memoryUsageStats.txt` to .gitignore or delete it.
- Last updated: 2026-12-20

## [AW-10] Rival party chosen at runtime (trainer-ID capacity)
- Source: PF-15
- Status: Needs testing
- Context (branch `feat/rival-party-by-starter`, commit 5f02b6b29, PR 9 merged into dev at 11dc88553):
  - Decided 2026-12-22: the rival uses only the vanilla trainer IDs, one per battle and starter type. Scripts pick the ID with `VAR_STARTER_MON`. `GetTrainerParty` (src/battle_setup.c:563) picks the Kanto, Johto or Hoenn party with `VAR_STARTER_SET`. Old saves do not need to stay compatible.
  - Johto and Hoenn parties are listed in `gRivalPartyVariants` (src/data/rival_parties.h). Each party is separate, so species, levels, moves, held items and party size can all differ by starter. Class, name, picture, trainer items and AI flags come from `gTrainers` and are shared by the three regions.
  - A battle or party missing from the table falls back to the Kanto party.
  - The party is read through `GetTrainerParty` for battle creation (src/battle_main.c:1548), battle transition (src/battle_setup.c:598) and prize money (src/battle_script_commands.c:5338). `GetPartySizeLimit` (src/scrcmd.c:2268) still reads `gTrainers`; it is only for gym leaders.
  - Removed the 24 variant IDs (743-766) and moved Brittany, Nick and Ben to 743-745. `NUM_TRAINERS` is 746 and `MAX_TRAINERS_COUNT` is still 800, so 746-799 (54 IDs) are free. Oak's Lab, Route 22 (early), Cerulean and S.S. Anne scripts are back to the vanilla three-way branch.
  - Verified: all 36 existing rival parties and the other 746 trainers match the previous build. In the emulator, all 9 starters at Cerulean and 5 each at Route 22 (early) and S.S. Anne sent out the right team, as did three new games at Oak's Lab (one per region). Prize money and party size follow the chosen party. Pokémon Tower falls back to the Kanto team.
- Remaining:
  - A normal playthrough with a Johto or Hoenn starter. Start a new game: on older saves the flags of Brittany, Nick and Ben do not carry over.
  - Parties for Pokémon Tower, Silph, Route 22 (late), Champion and Champion rematch are tracked in BG-5.
- Last updated: 2026-12-22
