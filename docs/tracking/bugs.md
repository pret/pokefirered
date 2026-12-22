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

(none)

## Closed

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
