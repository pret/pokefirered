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

## [AW-2] Friendship bar on summary screen
- Source: PF-12
- Status: Needs testing (playtest passed 2026-12-22; one comment to remove)
- Context: Friendship bar sprites created beside the EXP bar (`CreateFriendBarObjs`, src/pokemon_summary_screen.c:2346). `UpdateFriendBarObjs` (:4469) maps 0-255 across 6 fill tiles at 43 pts/tile. Max friendship is special-cased to show a full bar (:4492, commit 4e5a1cbbd; verified in code and in play). Commits d64fbd5, 2f29d08 ("Friendship tweaks"), 4e5a1cbbd.
- Remaining:
  - Remove the stale `// ADD:` comment at :2345.
  - Playtest: passed (2026-12-22 on 234a849e3; details in (local, gitignored) `playtests/2026-12-22-REPORT.md`): empty at 0, half at 128, just short at 254, completely full at 255, no bar on an egg.
  - The bar is labelled "EXP": see BG-13.
- Last updated: 2026-12-22

## [AW-3] Level-up learnset revision (original 252)
- Source: PF-8
- Status: Needs testing (balance playtest)
- Context: Learnsets revised for the original 252 species (commit 7fe1b1c). Base stats tweaked in the same period (333c6c7).
- Playtest notes from one Totodile run to badge 6 (2026-12-22 on 234a849e3; details in (local, gitignored) `playtests/2026-12-22-REPORT.md`):
  - Ampharos learns ThunderPunch at 30, now physical, and Shock Wave only at 38. Flaaffy evolves at 30 and learns Shock Wave at 32, so evolving on time leaves ThunderShock as the only special Electric move for 8 levels. TM34 covers it.
  - Feraligatr has no level-up Water move between Water Gun (17) and Hydro Pump (58), the same gap as vanilla. TM03 covers it.
- Remaining: Balance pass through playtesting. Hoenn species learnsets not yet covered by this pass; decide whether they're in scope. PF-9 (TM learnsets) is still open.
- Last updated: 2026-12-22

## [AW-4] XP on capture (optional setting)
- Source: ad-hoc (interacts with PF-6)
- Status: Needs testing; intro prompt blocked
- Context: `FLAG_SYS_EXP_ON_CATCH` (include/constants/flags.h:1376), mirrored into `expOnCatch` (include/battle.h:537). The capture script awards XP when the setting is on (data/battle_scripts_2.s:79-82). A GBA Kid NPC in Oak's Lab toggles the setting (data/maps/PalletTown_ProfessorOaksLab/scripts.inc:1459-1484). Default is off. Commits on the experience-on-capture branch were merged, then fixed in 80353df.
- Playtest: the catch setting passed (2026-12-22 on 234a849e3; details in (local, gitignored) `playtests/2026-12-22-REPORT.md`): Totodile stayed at 1147 EXP on a catch with it off; Sentret went from 35 to 67 with it on.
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
- Playtest: Brittany, Ben and Nick battled and beaten (2026-12-22 on 234a849e3; details in (local, gitignored) `playtests/2026-12-22-REPORT.md`). Nick returns after losing: see BG-12.
- Remaining:
  - Jer and Yang have no trainers yet.
  - Canon rival variants for Pokémon Tower, Silph, Route 22 (late), Champion, and Champion rematch are still needed.
  - Trainer-ID capacity is resolved by AW-10: 54 IDs are free (746-799).
- Last updated: 2026-12-22

## [AW-6] Gym challenge rules
- Source: ad-hoc (related to PF-6 level caps)
- Status: Needs testing (playtest passed 2026-12-22)
- Context: gym leaders + Giovanni and the Elite 4 revised (gym-leaders branch). Rule set, verified in code:
  - Party limit: an official outside the gym refuses a party larger than the leader's own (`GetPartySizeLimit`, src/scrcmd.c:2268). Pewter 2, Cerulean 3, Vermilion 3, Celadon 4, Fuchsia 4, Saffron 4, Cinnabar 4, Viridian 5. He stops checking once the leader is beaten. Commits 821caf0, face3e4, fixed in 42d86d0b9, Fuchsia and Saffron added in b657f42bd (see BG-6), Cinnabar and Viridian in fd64be4ad and 4744a4ba6 (AW-11). Viridian's official does not name the leader, whose identity is a secret until the battle. The number each official says is read from the same data since 7a049e2d1, so it follows a change of party size (verified in the emulator at all eight gyms).
  - One attempt: a blocker on the exit mat keeps the player in until the leader is beaten, in all eight gyms (data/scripts/gym_exit_blocker.inc; d0b09ad, f3122883a, PR 2). Saffron Gym no longer allows Escape Rope or Dig.
  - Reward: two copies of the leader's TM (e514533). Brock TM39, Misty TM03, Lt. Surge TM34, Erika TM19, Koga TM06, Sabrina TM04, Blaine TM38, Giovanni TM26.
  - Weather (2103aab): Pewter sandstorm, Cerulean rain, Celadon shade, Fuchsia fog, Cinnabar `WEATHER_SUNNY` (no effect, see PF-17). None in the others.
- Remaining:
  - Playtest: passed in all eight gyms (2026-12-22 on 234a849e3; details in (local, gitignored) `playtests/2026-12-22-REPORT.md`): exit blocked before the leader and open after, two copies of the right TM, weather as listed. Cinnabar and Viridian were reached by warp with boosted stats, so their difficulty is untested.
  - Gym weather: the Viridian drought hang (BG-2) is closed with Viridian Gym set to `WEATHER_NONE`, and harsh-sun gyms are PF-17.
- Last updated: 2026-12-23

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
- Status: Needs testing (playtest passed 2026-12-22; two decisions left)
- Context: Trade evolutions modified (5bf7cad). CUT trees removed from Kanto (662238d; the last three, in Celadon Gym, in f86f2135a), which de-emphasises HMs and fits the PF-3 Lantern direction. Oak gives 15 Poké Balls at start (211439a). Faster Nurse Joy (e20e6f8 + fix in 80353df). Johto Pokédex enabled at start (123d79e). Default player/rival name choices in the intro (401fa15).
- Playtest: passed (2026-12-22 on 234a849e3; details in (local, gitignored) `playtests/2026-12-22-REPORT.md`): default names, 15 Poké Balls, Johto species in the Pokédex, shorter Nurse Joy scene, Kadabra to Alakazam at 36, and no Cut tree in the way from Pallet to Fuchsia and Saffron.
- Remaining: Seven CUT trees remain in the Sevii Islands (Two Island, Three Island, Bond Bridge x2, Five Island, Five Isle Meadow x2): decide whether to remove them too. Decide whether the Cut HM/TM keeps any purpose now that Kanto's trees are gone.
- Last updated: 2026-12-22

## [AW-9] Pre-release cleanup (test scaffolding)
- Source: ad-hoc
- Status: Open — must close before any release build
- Context: `{ ITEM_RARE_CANDY, 99 }` in `gNewGamePCItems` (src/player_pc.c:102, `/*TODO remove after testing*/`, commit e8cac55). Untracked `memoryUsageStats.txt` in the repo root.
- Remaining: Remove the Rare Candies (or put them behind a debug build flag). Add `memoryUsageStats.txt` to .gitignore or delete it.
- Last updated: 2026-12-20

## [AW-11] Hard Mode option
- Source: PF-6
- Status: Needs testing (played through Koga 2026-12-23; lockout fixed)
- Context (branch `feat/hard-mode`, commits 2bf4a9624, fd64be4ad, cc7cff325, 4744a4ba6):
  - Chosen in the bedroom at the start of a new game, before the player can move, and confirmed with Yes/No (data/maps/PalletTown_PlayersHouse_2F/scripts.inc:28). Stored in `FLAG_SYS_HARD_MODE` (include/constants/flags.h:1377). Nothing changes it afterwards. Saves made before this are in Normal Mode.
  - No items in battle: trainer battles refuse the bag (src/battle_main.c:3189). In wild battles only Poké Balls can be used (`OpenContextMenu`, src/item_menu.c:1347). Opponents still use their items, and held items still work.
  - Battle style: always Set in battle (src/battle_main.c:2263), and locked in the option menu (src/option_menu.c:421).
  - No XP from captures: forced off in battle (src/battle_main.c:2283), and the GBA Kid refuses to change it (AW-4).
  - Level caps: new script command `checkgymlevelcap` (`ScrCmd_checkgymlevelcap`, src/scrcmd.c:2323). The cap is the level of the leader's strongest Pokémon minus 1, read from the trainer data, so it follows any rebalance. Currently Brock 13, Misty 20, Lt. Surge 25, Erika 31, Koga 43, Sabrina 45, Blaine 48, Giovanni 49. The official checks the party on entry, before the party limit (AW-6), until the leader is beaten. Eggs are ignored.
  - Cinnabar and Viridian had no official. Decided 2026-12-23: they get one in every mode, like the other gyms, with the party limit (AW-6) and the Hard Mode level cap (fd64be4ad, 4744a4ba6).
  - The playtest tool's `intro` takes `HARD`.
  - Verified in the emulator: the choice (both modes, declining, B does nothing). All eight gyms let a party in at the cap and refuse one level above it, and let it in again in Normal Mode or once the leader is beaten. Bag, switch prompt and capture XP compared between the modes. Misty still uses her Super Potion. Bag refused in the first rival battle. GBA Kid. Party limit in Hard Mode. Cinnabar and Viridian in both modes: party at and over the limit, and leader beaten; in Normal Mode, gym still locked.
  - Played from a new game through Koga three times (2026-12-23, merged with dev e181c2727 on branch `hard-mode-playtest`; details in (local, gitignored) `playtests/2026-12-23-REPORT-hard-mode.md`). All three beat Koga, with 9-11 trainer battles lost each and 73-172 minutes of grinding, all of it before Misty and Lt. Surge or earlier. Tries per leader in the three runs: Brock 1/2/2, Misty 5/1/4, Lt. Surge 2/4/1, Erika 1/2/3, Koga 2/1/1. Double battles and the old man's catching tutorial work.
  - Verified in play: a loss can lock the team out. The official checks the level cap on every entry until the leader is beaten, but the gym's trainers and the leader's own Pokémon give experience, so a Pokémon that entered at the cap is refused on the retry (Misty twice, Lt. Surge, Koga). Levels cannot go down, so the player has to raise others.
  - Lockout fixed (27d9a3002). Decided 2026-12-23: a loss raises that gym's cap to the highest level in the party that lost, never below the normal cap. `RaiseGymLevelCapAfterWhiteOut` (src/field_specials.c:2573) runs on every whiteout on a gym's map in Hard Mode (src/overworld.c:250) and stores the level in `VAR_GYM_LEVEL_CAPS` (0x408D, 8 variables that were unused, so the save layout is the same). `GetGymLevelCap` (src/scrcmd.c:2292) uses it, and the official states the raised cap. Rejected: no experience at the cap (feels bad to play), leaving the gym at will (does not cover the leader's own experience), a flat +1 (too little at Erika and Koga by estimate).
  - Verified in the emulator, some cases with levels, HP or map set in memory: after a real loss to Koga a party with a L44 is let in again, and L45 is refused with "Lv. 44". Losing to a gym trainer (Misty's) and fainting from poison count too. A party that lost below the cap keeps the normal cap. A later loss never lowers it. Each of the eight gyms has its own value. Losses outside gyms and in Normal Mode change nothing. The value survives saving.
- Remaining:
  - Decide what to do about passing a cap before reaching the gym, which the lockout fix does not change: clearing Mt. Moon puts a team of three at L18-20, against Misty's cap of 20.
  - Consider whether leaders should still heal in Hard Mode: Erika and Koga each won a battle by healing their last or second Pokémon from 2% and 32% to full.
  - Not tested in play: the Teachy TV and the Berry Pouch in Hard Mode, an Egg in the party at a gym, and anything after Koga.
- Last updated: 2026-12-23
