# Bug Tracker

Defects found in playtesting or code review. Fixed bugs move to the Closed section with the commit hash.

Format per entry:
```
## [BG-N] Title
- Status: Open / In progress / Needs testing / Closed
- Severity: Low / Med / High
- Repro: numbered steps
- Expected / Actual:
- Suspected cause: (mark verified vs. hypothesis, cite file:line when known)
- Proposed fix:
- Added: YYYY-MM-DD
```

---

## Open

## [BG-5] Rival uses Kanto-starter teams from Pokémon Tower onward when the player chose Johto/Hoenn
- Status: Open
- Severity: Med
- Repro:
  1. New game, JOHTO set, take Cyndaquil. The rival takes Totodile.
  2. Beat the rival at Cerulean and S.S. Anne. His last Pokémon is Totodile, then Croconaw, which is correct.
  3. Fight the rival at Pokémon Tower 2F, then at Silph Co. 7F.
- Expected / Actual: Expected: Croconaw at the Tower and Feraligatr (or Croconaw) at Silph. Actual: **Wartortle L25** at the Tower and **Blastoise L40** at Silph, both observed in run 2.
- Suspected cause:
  - Verified: trainer_parties.h has Johto/Hoenn variants only for OaksLab, Route22Early, Cerulean and SsAnne. PokemonTower, Silph, Route22Late and Champion have only the Squirtle, Bulbasaur and Charmander parties.
  - Verified: these scripts branch only on `VAR_STARTER_MON` and ignore `VAR_STARTER_SET`: data/maps/PokemonTower_2F/scripts.inc:31-33, data/maps/SilphCo_7F/scripts.inc:45-47, data/maps/Route22/scripts.inc:184-186, data/maps/PokemonLeague_ChampionsRoom/scripts.inc:104-106 (first battle) and :110-112 (rematch).
- Tracking: this is the open "Remaining" item in AW-5. No longer blocked: AW-10 (commit 5f02b6b29) added the runtime party lookup, so no new trainer IDs or script branches are needed.
- Proposed fix: add Totodile/Chikorita/Cyndaquil/Mudkip/Treecko/Torchic parties for Tower, Silph, Route 22 (late) and Champion (first fight and rematch) to trainer_parties.h, and one entry per battle and starter type to `gRivalPartyVariants` (src/data/rival_parties.h). The BG-4 evolution fix is merged, so nothing blocks this.
- Added: 2026-12-22

## [BG-7] Fuchsia Mart sells Safari Balls for ₽0
- Status: Open
- Severity: Low
- Repro:
  1. Go to the Fuchsia City Mart.
  2. Talk to the clerk and choose BUY.
- Expected / Actual: Expected: Safari Ball with a non-zero price, or not stocked. Actual: the list shows "SAFARI BALL 0". I didn't buy any; whether they work at 1.5x outside the Safari Zone is a hypothesis.
- Suspected cause:
  - Verified: data/maps/FuchsiaCity_Mart/scripts.inc:28 adds `ITEM_SAFARI_BALL`. This came in with be89eac6b "Tweak Mart offerings".
  - Verified: src/data/items.json:86 gives Safari Ball `"price": 0`, the vanilla value, because it was never meant to be sold.
- Proposed fix: set a price, for example on par with Net Ball at 1000, or remove it from the Mart list if it was added by mistake. If kept, decide how it should behave outside the Safari Zone.
- Added: 2026-12-22

## [BG-8] Game reset to the intro in the middle of a trainer battle (not reproduced)
- Status: Open (reproduced 2026-12-23; the repro is a playtest tool fault, independently confirmed; the first sighting is unproven)
- Severity: High (if real)
- Repro (only seen once):
  1. Load (local, gitignored) `playtests/2026-12-22-run3-squirtle/saves/cerulean.sav`. This is the run 3 save just before the Cerulean rival, though from the replay rather than the crashing attempt.
  2. Walk north to trigger the rival. Team: Wartortle L23, Aipom L20, Machop L9.
  3. In the crashing attempt, Aipom led and used Scratch against the rival's Pidgeotto L17 for about 4 turns.
- Expected / Actual: Expected: the battle continues. Actual: the game returned to the GAME FREAK intro (`CB2_Intro`), with `gBattleOutcome` 0 and the party data in RAM from before. The same matchup on the replay did not crash.
- Suspected cause: hypothesis only.
  - It may share a root cause with BG-9 (enemy party data corruption after the AI uses an item).
  - It could also be an emulator/harness artifact.
  - The battle-related dev changes I reviewed (move split, Thick Fat, Aipom Stick/Thick Club, expOnCatch fields added at the end of `BattleScripting`) don't show an obvious fault.
- Proposed fix: replay the battle several times from the save with mGBA logging on, using the new `pt_pc` probe in tools/playtest/shim.c. Save a state every turn so the frame before the reset can be inspected. Close the ticket if it doesn't reproduce after about 10 tries.
- Added: 2026-12-22
- Repro attempts: not reproduced in 10 of 10 replays from the save, with varied timing, 7-10 Aipom turns each and a state saved every turn (2026-12-22 on 234a849e3; details in (local, gitignored) `playtests/2026-12-22-REPORT.md`). Decided 2026-12-22: keep open for at least one more round of testing before closing, even though this round reached the "about 10 tries" above.
- Root cause of the 2026-12-23 repro (verified): the playtest tool. Right after a reset mGBA restores a THUMB savestate one instruction too early, so one instruction runs twice at the start of a tool call. Against Misty in Hard Mode the state had been saved inside `GetSubstruct` (src/pokemon.c), just before its jump table, so the game jumped to a garbage address and reset. It happened every time from that state, and never with the state loaded twice (tools/playtest/shim.c, `pt_load_state`, cb4a66fea). That the first sighting had the same cause is a hypothesis: that state no longer exists. States and steps: (local, gitignored) `playtests/2026-12-23-bg8-bg9-repro/`.
- Independent check, 2026-12-23 (verified for the saved Misty battle, on the ROM of cb4a66fea):
  - All steps of the repro README gave the expected results. With the old loader the state resets even with no buttons pressed.
  - Cause, both directions: loading exactly and then repeating one instruction by hand brings the reset back; the old load with its program counter corrected by 2 bytes does not reset.
  - More precise than the root cause above: a single load is wrong only when the CPU is in ARM mode and the saved THUMB program counter is not a multiple of 4 (791 of 791 such loads were 2 bytes early, 2026 of 2026 others exact).
  - Compared with runs that were never reloaded, the fixed loader matched exactly at 216 of 216 points; the old one differed at 40 of 216.
  - No reset or Bad EGG in 96 battles from the two saved states with the fixed loader, with varied timing and moves (many played out alike).
  - Limits: only mGBA 0.8.4 was used, and the first sighting was not tested.
- Last updated: 2026-12-23

## [BG-9] Foe name shows as "Bad EGG" after a trainer uses a healing item (not reproduced)
- Status: Open (reproduced 2026-12-23; the repro is a playtest tool fault, independently confirmed; the first sighting is unproven)
- Severity: Med
- Repro (only seen once):
  1. Load (local, gitignored) `playtests/2026-12-21-run1-bulbasaur/saves/before-Surge.sav`.
  2. Fight Lt. Surge with Nidoqueen leading.
  3. Wait for Surge to use a Super Potion on Flaaffy while it's at low HP and not yet poisoned.
- Expected / Actual: Expected: "Foe FLAAFFY used TACKLE!". Actual: every later message read "Foe Bad EGG …", for example "NIDOQUEEN's POISON POINT poisoned Foe Bad EGG!". The HP box still said FLAAFFY. A replay where Surge used Super Potion and then Full Heal on a poisoned Flaaffy didn't show it, and Erika's, Koga's and Sabrina's Hyper Potions never showed it either.
- Suspected cause: hypothesis. Battle message names come from `GetMonData(…, MON_DATA_NICKNAME)` on gEnemyParty. "Bad EGG" means that mon's box checksum failed, so something wrote to gEnemyParty[n] without recomputing the checksum around the AI item use. No dev change I reviewed touches that path, so this may be a vanilla timing issue made visible by the new AI items.
- Proposed fix: reproduce first, then add a debug check of the enemy mon's checksum after the AI's item use (`HandleAction_UseItem` / opponent `SetMonData`).
- Added: 2026-12-22
- Repro attempts: not reproduced in 26 battles from the save. In 14 of them Surge healed a Flaaffy that was not poisoned, and the next 4-15 turns were watched (2026-12-22 on 234a849e3; details in (local, gitignored) `playtests/2026-12-22-REPORT.md`). No enemy mon had its Bad EGG flag set.
- Lead, hypothesis: `GetMonData` / `SetMonData` decrypt the party data in place, so a read from an interrupt at that moment would fail the checksum. No such read was found in `VBlankCB_Battle`; other interrupt handlers were not checked.
- Root cause of the 2026-12-23 repro (verified): the same playtest tool fault as BG-8. Against Misty, Bellsprout became "Bad EGG" and went from L19 to L27, because its stored checksum no longer matched its data. It happened every time from that state; with the fixed tool (cb4a66fea) the same commands gave a normal win and L20. That the first sighting had the same cause is a hypothesis. States and steps: (local, gitignored) `playtests/2026-12-23-bg8-bg9-repro/`.
- Independent check, 2026-12-23 (verified for the saved Misty battle, on the ROM of cb4a66fea; the general results are under BG-8):
  - The saved state is healthy: every party checksum is valid. The damage starts after the load.
  - Path: the state was saved in `GetMonData3` -> `GetBoxMonData3` -> `CalculateBoxMonChecksum` -> `GetSubstruct` -> `__umodsi3`. The repeated shift makes `personality % 24` return 93404522 instead of 2, so the checksum is computed from the wrong data and no longer matches.
  - Repeating that one instruction by hand after an exact load gives the same Bad EGG; correcting the old load by 2 bytes gives the normal win.
  - Limits: the first sighting (Lt. Surge's Flaaffy) was not tested.
- Last updated: 2026-12-23

## [BG-11] Pokédex rewards broken since KANTO_DEX_COUNT became 251 (Oak's rating, diploma, Trainer Card star)
- Status: Open
- Severity: Low
- Repro (from code, not observed in play):
  1. Catch between 150 and 249 species with national numbers up to 251.
  2. Ask Prof. Oak to rate the Pokédex.
- Expected / Actual: Expected: a rating that matches the count. Actual: the "fewer than 10" text.
- Suspected cause:
  - Verified in code: commit 123d79ec1 set `KANTO_DEX_COUNT` to `NATIONAL_DEX_CELEBI` (include/constants/pokedex.h:425). `GetProfOaksRatingMessageByCount` (src/prof_pc.c) has tiers only up to 150, then checks for exactly 250 or 251. Everything between falls through to `PokedexRating_Text_LessThan10` (src/prof_pc.c:103).
  - Verified in code: at exactly 250 it still exempts only Mew.
  - Verified in code: `HasAllKantoMons` (src/pokedex.c:110) now needs numbers 1-250, including Mew, Lugia and Ho-Oh. It gates the Celadon diploma (data/maps/CeladonCity_Condominiums_3F/scripts.inc:19) and a Trainer Card star (src/trainer_card.c:850).
- Proposed fix: decide first whether these rewards should cover 151 or 251 species.
  - 151: use a separate constant for them and leave `KANTO_DEX_COUNT` for the Pokédex display.
  - 251: add rating tiers from 150 to 250 and exclude the unobtainable mythicals.
- Added: 2026-12-22

## [BG-12] Nick in Cerulean can be battled without limit
- Status: Open
- Severity: Med
- Repro:
  1. Load (local, gitignored) `playtests/2026-12-22-run4-totodile/saves/nick-returned.sav`. Nick has already been beaten and is back.
  2. Talk to Nick at 39,11 and win the battle.
  3. Leave Cerulean, come back, and repeat.
- Expected / Actual: Expected: Nick is gone after losing, like Ben in Mt. Moon. Actual: he disappears, but returns when the map is reloaded. Each win pays ₽1200 and gave Croconaw L29 441 EXP. Screenshot: `playtests/2026-12-22-run4-totodile/screenshots/30-nick-returned.png`.
- Suspected cause:
  - Verified in code: his object has `"flag": "0"` (data/maps/CeruleanCity/map.json:199), so `removeobject` in `CeruleanCity_EventScript_Nick` (data/maps/CeruleanCity/scripts.inc:360) has no flag to set and lasts only until the map reloads.
  - Verified in code: his script never checks whether he was beaten. `trainerbattle_earlyrival` (scripts.inc:369) goes straight to `EventScript_DoNoIntroTrainerBattle` (src/battle_setup.c:854), which does not check the trainer flag.
  - Verified in play: beaten again from the save above.
- Proposed fix: give him a flag, as Ben has (`FLAG_BEAT_BEN_MT_MOON`: data/maps/MtMoon_B2F/map.json:187, set at data/maps/MtMoon_B2F/scripts.inc:79).
- Added: 2026-12-22

## [BG-13] Friendship bar on the summary screen is labelled "EXP"
- Status: Open
- Severity: Low (cosmetic)
- Repro:
  1. Open a Pokémon's summary and go to the Skills page.
  2. Look at the bar under its picture.
- Expected / Actual: Expected: a bar that reads as friendship. Actual: it has the same "EXP" label and colours as the real EXP bar on the same page, so it looks like a second EXP bar. Screenshot (local, gitignored): `playtests/2026-12-22-partC/friend-128-p2.png`.
- Suspected cause: verified in code: `CreateFriendBarObjs` (src/pokemon_summary_screen.c:4415) loads `gSummaryScreen_ExpBar_Gfx`, which includes the "EXP" cap tiles.
- Proposed fix: give the bar its own cap tiles, for example a heart. Related: AW-2.
- Added: 2026-12-22

## Closed

## [BG-6] Gym gatekeeper party limit never triggers at Vermilion and Celadon (and likely Cerulean)
- Status: Closed (2026-12-22, PR 8 merged into dev at b7115f4e4; fix in 42d86d0b9, f86f2135a and b657f42bd)
- Severity: Med
- Repro:
  1. Get HM01 from the S.S. Anne captain (this advances `VAR_MAP_SCENE_VERMILION_CITY`). It is not required to reach the Vermilion gym; see the correction below.
  2. Walk to the Vermilion Gym door with 4 or more Pokémon in the party.
  3. Same for Celadon (limit 4) with 5 or more Pokémon.
- Expected / Actual: Expected: the gatekeeper stops you and asks you to deposit down to 3 (Vermilion) or 4 (Celadon). Actual: you walk straight in. This was observed at Vermilion in run 2 with 4 Pokémon. After that I kept to the limits voluntarily.
- Suspected cause:
  - Verified: the Vermilion trigger (data/maps/VermilionCity/map.json, coord event at 14,26) fires only when `VAR_MAP_SCENE_VERMILION_CITY == 0`. data/maps/SSAnne_CaptainsOffice/scripts.inc:21 sets that var to 1, then SSAnne_Exterior/scripts.inc:26 sets it to 2 and VermilionCity/scripts.inc:14 sets it to 3. So the trigger works only until the Captain's scene, and never after it.
  - Verified: the Celadon trigger (data/maps/CeladonCity/map.json, coord event at 11,31) also keys on `VAR_MAP_SCENE_VERMILION_CITY == 0`, which looks like a copy-paste. By Celadon the var is 3.
  - Verified in code, not observed in play: the Cerulean trigger (CeruleanCity/map.json, 31,22) keys on `VAR_MAP_SCENE_CERULEAN_CITY_RIVAL == 0`, and CeruleanCity/scripts.inc:56 sets that var to 1 after the rival battle. That battle normally comes before Misty. My parties were at 3 or fewer there, so I couldn't see it happen.
  - Pewter's trigger, on `VAR_MAP_SCENE_PEWTER_CITY`, worked in run 2.
  - Correction, verified: Cut is not needed to reach Lt. Surge. Commit 662238d4b removed Vermilion's only Cut tree (19,24). On a save from before the S.S. Anne, with no Cut in the party, the player walked to the gym and the gatekeeper worked. Surge before the S.S. Anne is intended (user decision, 2026-12-22).
  - Verified in code: the Vermilion and Cerulean triggers also never check the leader, so beating Surge before the S.S. Anne, or Misty before the rival, leaves the gatekeeper stopping you after the win.
  - Related: AW-6 (gym challenge rules; League Officials added in face3e4).
- Fix (commit 42d86d0b9, branch `bug/gym-gatekeeper-party-limit`, PR 8 merged into dev at b7115f4e4): all four triggers now use `VAR_TEMP_2 == 0`, as the gym exit blockers do, and each `*_EventScript_GymEntrance` starts with `goto_if_set FLAG_DEFEATED_<LEADER>, EventScript_ReleaseEnd`. No new save data.
  - Related fix (commit f86f2135a): removed the three remaining Cut trees in Celadon Gym. They walled off Erika while the exit blocker kept the player inside, so entering without Cut trapped the player.
  - Verified in play: after beating each leader, all four gatekeepers let the player back in without stopping them. With the leader unbeaten, Vermilion refused a party of 4 and admitted 3, and Cerulean admitted 3. Erika can be reached without Cut on a fresh entry.
  - Verified with a temporary build without the flag check, on saves with the story vars already advanced: all four gatekeepers fired.
  - Extension (commit b657f42bd): added the missing officials at Fuchsia (Koga) and Saffron (Sabrina), limit 4 each, with the same trigger and flag check. Saffron's official uses `FLAG_HIDE_SAFFRON_CIVILIANS`, so he appears once Silph Co. is cleared and the Rocket grunt leaves the gym door.
    - Verified in play: both refuse 5, admit 4, and let a party of 5 back in after the leader is beaten. The unbeaten Saffron cases used a temporary build with that gym's exit blocker disabled, to walk out of a save made inside.
  - Verified in one normal playthrough, all six gyms (2026-12-22 on 234a849e3; details in (local, gitignored) `playtests/2026-12-22-REPORT.md`): Pewter refused 4 and admitted 2; Cerulean refused 4 and admitted 3; Vermilion (after HM01) refused 5 and admitted 3; Celadon, Fuchsia and Saffron refused 5 and admitted 4. After each win a party over the limit walked in.
- Added: 2026-12-22

## [BG-4] Johto/Hoenn evolutions are always cancelled before the National Dex (incl. Johto/Hoenn starters)
- Status: Closed (2026-12-22, PR 7 merged into dev at 251c7c03c; fix in c12f89c1d)
- Severity: High
- Repro:
  1. New game. At Oak's lab, pick JOHTO and take Cyndaquil (or any Johto or Hoenn starter).
  2. Level it past 14.
  3. Alternatively, level any wild Johto Pokémon past its evolution level: Sentret, Hoppip, Mareep, Marill, Spinarak, Ledyba, Golbat → Crobat, and so on.
- Expected / Actual: Expected: Cyndaquil evolves into Quilava at 14. Actual: it never evolves. In run 2 it stayed Cyndaquil to L45, which crippled the starter for the whole run.
- Suspected cause:
  - Verified: src/evolution_scene.c:641 forces `EVOSTATE_CANCEL` whenever `!IsNationalPokedexEnabled() && tPostEvoSpecies > SPECIES_MEW`. The same check is at src/evolution_scene.c:1099 for the trade scene.
  - Verified: about 34 evolutions available in the current wild pool hit this check, e.g. Chikorita, Cyndaquil, Totodile, Sentret, Hoppip/Skiploom, Mareep/Flaaffy, Marill, Golbat→Crobat, Eevee→Espeon/Umbreon (now stone evolutions), Onix→Steelix, Scyther→Scizor, Slowpoke→Slowking, Poliwhirl→Politoed.
  - Related, hypothesis, not tested: `SpeciesToPokedexNum` (src/pokemon.c:5878) returns 0xFFFF for species above `KANTO_SPECIES_END` without the National Dex. Hoenn starters and their evolutions may not register in the Pokédex. src/pokemon.c:5166 has the same kind of gate on trade-item evolutions.
- Proposed fix:
  - Remove the auto-cancel blocks at evolution_scene.c:641 and :1099, or replace `> SPECIES_MEW` with a check against the dex that is actually enabled. Commit 123d79ec1 already widened `KANTO_DEX_COUNT` to Celebi.
  - Because Hoenn starters are offered, gating on Johto alone still leaves Treecko, Torchic and Mudkip broken. Removing the block is the simplest fix.
  - Review pokemon.c:5166 and :5878 at the same time.
- Fix (commit c12f89c1d, branch `bug/national-dex-evolutions-broken`, PR 7 merged into dev at 251c7c03c): evolutions no longer check the National Dex. The National Dex itself still unlocks after the League; enabling it from the start was rejected because it blocks the first Elite Four visit (data/maps/IndigoPlateau_PokemonCenter_1F/scripts.inc:8) and opens the Sevii post-game early.
  - src/evolution_scene.c: removed the auto-cancel blocks from `Task_EvolutionScene` and `Task_TradeEvolutionScene`.
  - src/party_menu.c: removed `MonCanEvolve`. It let Johto stone evolutions through to the scene, which cancelled them after the stone was spent.
  - src/pokemon.c:5874: `SpeciesToPokedexNum` always returns the national number, so the summary screen and Hall of Fame no longer show "???" above 151.
  - Verified, same inputs before and after the fix, without the National Dex: Rare Candy on Cyndaquil L38 (existing run 2 save) and Treecko L17 gave no evolution before, Quilava and Grovyle after. Moon Stone on Eevee was spent with no evolution before, Umbreon after. Cyndaquil's summary number was "???" before, 155 after.
  - Verified in code: seen/caught flags were never gated, so the "may not register" hypothesis above is wrong. Hoenn species stay hidden in the Pokédex list until the National Dex; accepted for now.
  - Verified in play after normal battles (2026-12-22 on 234a849e3; details in (local, gitignored) `playtests/2026-12-22-REPORT.md`): Totodile at 18 and 30, Mudkip at 16, wild-caught Sentret at 15, wild-caught Mareep at 15 and 30. Summary numbers 159, 160, 162, 180 and 259 show correctly.
  - Not tested: the trade scene and the Hall of Fame screen. No evolution uses a trade method since 5bf7cadf8, so the trade scene and the check at src/pokemon.c:5166 (left as is) are unreachable.
- Added: 2026-12-22
- Last updated: 2026-12-22

## [BG-3] Game hard-freezes on Unown encounters in Pokémon Tower 3F–6F
- Status: Closed (2026-12-22, PR 6 merged into dev at 277529dca; fix in c9a6a5cab)
- Severity: High
- Repro:
  1. Load (local, gitignored) `playtests/2026-12-22-run2-cyndaquil/saves/tower2f.sav` (any save that can reach the Tower works).
  2. Walk to Pokémon Tower 3F, 4F, 5F or 6F without a Repel.
  3. Walk in the encounter area until a wild battle should start. Unown is in slot 6 (all four floors) and slot 10 (4F–6F), about 6% of encounters.
- Expected / Actual: Expected: a wild Unown battle starts. Actual: the screen freezes with the map-name popup still up. Start does nothing, and input is no longer read. In one case the game later reset to the copyright screen. It happened three times across runs 2 and 3.
- Suspected cause:
  - Verified: `GenerateWildMon` (src/wild_encounter.c:226) handles Unown by computing `chamber = mapNum - MAP_NUM(MAP_SEVEN_ISLAND_TANOBY_RUINS_MONEAN_CHAMBER)` (line 237) and indexing `sUnownLetterSlots[chamber][slot]` (line 238). Outside the Tanoby chambers that index is out of bounds. The value read can be a letter Unown can never have, so the `do/while` in `GenerateUnownPersonalityByLetter` (line 243) never ends.
  - Verified: sampling the program counter of the frozen game showed the CPU spinning in `GenerateUnownPersonalityByLetter`, `GetUnownLetterByPersonalityLoByte` and `Random`.
  - Verified: Unown was added to `sPokemonTower3F–6F_FireRed` in src/data/wild_encounters.json by commit ec1051960 ("Revise Pokemon Tower and Power Plant").
- Proposed fix:
  - Data: remove Unown from the Tower tables, or move it to the Tanoby chambers.
  - Code guard, so a future table edit can't reintroduce it: in `GenerateWildMon`, only use `sUnownLetterSlots` when the player is in a Tanoby chamber. Otherwise use `CreateMonWithNature`, or `GenerateUnownPersonalityByLetter(Random() % NUM_UNOWN_FORMS)`. Bounds-check `chamber` either way.
  - Optional: have the encounter-table tooling (encounter-page.py) flag Unown outside Tanoby.
- Fix (commit c9a6a5cab, branch `bug/unown-crash-encounter`, PR 6 merged into dev at 277529dca): Unown stays in the Tower. New `ChooseUnownLetter` (src/wild_encounter.c:243) uses `sUnownLetterSlots` only inside the seven Tanoby chambers (map group and number both checked) and returns `Random() % NUM_UNOWN_FORMS` everywhere else. Encounter tables unchanged.
  - Verified, in temporary builds with every Tower 4F slot set to Unown: the old code froze in 2 of 4 encounters; the fixed code started 25 of 25 battles.
  - Verified, with a temporary self-test: all 7 chambers x 12 slots still give their table letter, and all 28 letters appear in the Tower.
  - Verified in play with no Repel (2026-12-22 on 234a849e3; details in (local, gitignored) `playtests/2026-12-22-REPORT.md`): 5 wild Unown in 73 counted encounters and no freeze. 3F 2 of 17, 4F 1 of 6, 5F 1 of 39, 6F 1 of 11. One was caught and shows as No 201 with its letter.
  - Not done: the optional encounter-page.py check.
- Added: 2026-12-22
- Last updated: 2026-12-22

## [BG-10] Held-item evolutions can't be triggered (King's Rock, Metal Coat, Dragon Scale, Up-Grade, Deep Sea items)
- Status: Closed (2026-12-22, PR 11 merged into dev at f0f75575b; fix in 6d210f913, 3e7928f66 and 548f9bbb5)
- Severity: Med
- Repro (from code, not observed in play):
  1. Get a King's Rock and a Poliwhirl.
  2. In the bag, choose USE on the King's Rock.
- Expected / Actual: Expected: pick Poliwhirl and it evolves into Politoed. Actual: Oak's "this isn't the time to use that" message.
- Suspected cause:
  - Verified in code: commit 5bf7cadf8 changed these from trade evolutions to `EVO_ITEM` in src/data/pokemon/evolution.h, but the items were not made usable. In src/data/items.json all six are still `ITEM_TYPE_BAG_MENU` with `FieldUseFunc_OakStopsYou`.
  - Verified in code: they have no entry in `gItemEffectTable` (src/data/pokemon/item_effects.h), and `IS_POKEMON_ITEM` (include/constants/items.h:462) stops at the last berry, below these item IDs.
  - Affected: Politoed, Slowking, Steelix, Scizor, Kingdra, Porygon2, Huntail, Gorebyss.
- Proposed fix:
  - Set the six items to `ITEM_TYPE_PARTY_MENU` with `FieldUseFunc_EvoItem`, like the Sun Stone.
  - Give them an `ITEM4_EVO_STONE` effect. `gItemEffectTable` is indexed by `item - ITEM_POTION`, so either extend it and `IS_POKEMON_ITEM` or special-case these items. Check every user of both, including the battle AI.
  - Check that they still work as held items.
- Fix (commit 6d210f913, branch `bug/held-item-evolutions`): the six items now work like evolution stones.
  - src/data/items.json: all six are `ITEM_TYPE_PARTY_MENU` with `FieldUseFunc_EvoItem`. Hold effects unchanged.
  - src/data/pokemon/item_effects.h: `gItemEffectTable` extended to `ITEM_UP_GRADE`; the six items share `sItemEffect_EvoHeldItem`. Other held items in that range are NULL (no effect).
  - include/constants/items.h: `IS_POKEMON_ITEM` now ends at `ITEM_UP_GRADE`, named `LAST_POKEMON_ITEM` (commit 3e7928f66). A `STATIC_ASSERT` after `gItemEffectTable` fails the build if the two disagree (verified by moving the limit).
  - src/party_menu.c:5319: `GetItemEffectType` now returns `ITEM_EFFECT_NONE` for items in the range with no table entry, such as Leftovers (commit 548f9bbb5). No current caller reaches this case (from code). Verified in play: USE on Leftovers, BlackGlasses, Quick Claw and BrightPowder gives Oak's message; with a temporary build that let them (and Silk Scarf) open the party screen, all five gave "It won't have any effect" and were not spent.
  - Re-verified in play after these changes: all eight evolutions. No regression in Water Stone, Moon Stone, Rare Candy, HP Up, PP Up, Potion, Super Potion or Revive in the field. Items were not tested in battle.
  - Verified in play, without the National Dex: before the fix, six of the eight did not evolve (Politoed and Slowking were not tried; the code gave them the same cause); all eight evolve after it and one item is spent. Metal Coat on Cyndaquil has no effect and is not spent. The party screen shows "No use." for Pokémon that can't evolve with it. GIVE still works (Metal Coat on Cyndaquil).
  - Not tested: hold effects in battle (that code and data are unchanged).
  - Verified in data: before the post-game, only Up-Grade can be obtained (held by wild Porygon, Route 10). King's Rock, Metal Coat, Dragon Scale and another Up-Grade are item balls on Five to Seven Island. The Deep Sea items and Clamperl can't be obtained. Moving them earlier is a separate balance decision.
- Added: 2026-12-22
- Last updated: 2026-12-22

## [BG-2] Viridian Gym hangs on entry (WEATHER_DROUGHT)
- Status: Closed (2026-12-21, workaround). Branch `fix/viridian-gym-drought-weather` (9ecdbc8) is merged into dev (dev at 4a9e4b9). data/maps/ViridianCity_Gym/map.json:8 is now `"weather": "WEATHER_NONE"`. Drought weather in the gym returns only through PF-17.
- Severity: High (softlock entering a gym on the critical path)
- Repro:
  1. On dev, enter Viridian Gym.
- Expected / Actual: The map loads and the player has control. / The screen stays black and the game hangs.
- Suspected cause (from the PF-17 write-up, not re-checked here): commit 2103aab27 set the gym to `WEATHER_DROUGHT`. FireRed's `LoadDroughtWeatherPalette` is an empty stub (src/field_weather.c:890-895), so `loadDroughtPalsIndex` never reaches 32 and `Drought_Main` step 2 (src/field_weather_effects.c:237) loops forever.
- Proposed fix:
  - Workaround (on the branch): set Viridian Gym to `WEATHER_NONE`.
  - Proper fix: PF-17. Restoring the stub alone stops the hang but gives a wrong tint, so don't merge that piece by itself.
- Added: 2026-12-21

## [BG-1] Pallet Town parcel NPC: talking to her before the trigger tile skips the Oak's Parcel handoff
- Status: Closed (2026-12-20, commit add2389 on dev)
- Severity: Med (the parcel is missed on this path; confirm whether the normal Viridian Mart delivery still works as a fallback)
- Repro:
  1. Leave Oak's Lab at the start of the game. The Pallet Town NPC who gives Oak's Parcel as a shortcut is standing on the route toward Route 1.
  2. Instead of walking into her trigger square, talk to her first. She says something about copying a Trainer Tips sign.
  3. Walk past her toward Route 1.
- Expected: She stops the player and hands over Oak's Parcel, the same as when the player walks into the trigger square.
- Actual: She never stops the player and no parcel is given. On reloading Pallet Town she resets to her normal position.
- Suspected cause (hypothesis, not verified): the parcel handoff is attached only to the trigger square's script. The NPC's own talk script is a separate entry point that has different dialogue and doesn't give the item or advance the same state. Check the Pallet Town map scripts (coord event vs. object event script) and the var/flag the trigger gates on.
- Proposed fix (either):
  - A. Make the NPC's initial talk script the same as the trigger square's script, as one shared label that both entry points reach, guarded by the same flag/var.
  - B. Extend the trigger to every square around her for the post-lab sequence, so the handoff fires however the player approaches.
  - Peer note: A removes the divergence at its source, since both entry points run the same logic. B only closes the walk-adjacent cases and leaves the talk path inconsistent. A is the more robust choice. B could be added on top if she should also stop players who walk past without talking.
  - Whichever is used, set the handoff flag inside the shared script so the parcel can't be given twice.
- Fix (option A), in data/maps/PalletTown/scripts.inc:
  - Both entry points now call the shared subroutine `PalletTown_EventScript_GetOaksParcelEarlier`: the trigger square (`PalletTown_EventScript_SignLadyTrigger`) and the talk script (`PalletTown_EventScript_SignLady` → `goto_if_eq SIGN_LADY_READY, TRUE, PalletTown_EventScript_SignLadyStartShowSign`).
  - Double-give guard: the shared script sets `VAR_MAP_SCENE_PALLET_TOWN_SIGN_LADY = 1` and `SIGN_LADY_READY = FALSE` before `giveitem_msg ITEM_OAKS_PARCEL`. After that, talking to her goes to `SignLadyJustShowedSign`.
  - The shared script also sets `VAR_MAP_SCENE_VIRIDIAN_CITY_MART = 1` and `VAR_MAP_SCENE_PALLET_TOWN_PROFESSOR_OAKS_LAB = 5`, so the Viridian Mart delivery is skipped and Oak's Lab plays the correct scene.
  - data/text/sign_lady.inc: `PalletTown_Text_SignsAreUsefulArentThey` now reads "Please deliver that to PROF. OAK!". The unused sign-copying dialogue was removed.
- Added: 2026-12-20
