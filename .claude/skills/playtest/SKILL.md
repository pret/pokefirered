---
name: playtest
description: Build pokefirered and play-test it headlessly as a player (walk, talk, battle, use menus, take screenshots, read game state). Use after changing maps, scripts, text, battle or UI code, or whenever asked to run, play, screenshot or verify the game.
---

# Build, play, verify

`tools/playtest/playtest.py` drives mGBA's core without a window. Run it from the
repository root; `--help` lists every command. Only load the `pokefirered.gba`
built from this repository.

## The loop

1. **Build.** A new worktree has no compiler, because `tools/agbcc` is gitignored:

   ```bash
   [ -d tools/agbcc ] || cp -r "$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")/tools/agbcc" tools/agbcc
   make -j"$(nproc)"
   ```

   On an unmodified tree, `sha1sum -c firered.sha1` must pass. After a gameplay
   change it is expected to fail.

2. **Start.** Either continue from an in-game save, or power on fresh:

   ```bash
   tools/playtest/playtest.py "sav build/playtest/route1.sav" info "map 8" shot
   tools/playtest/playtest.py new "wait 1500" shot
   ```

   Saves live in `build/playtest/`, which is gitignored, so a new checkout has none.
   Make one by playing the intro (below), saving in-game, then `writesav FILE`.

3. **Play.** Each call resumes where the last one stopped:

   ```bash
   tools/playtest/playtest.py "goto 12,1" "walk U3" info
   ```

4. **Verify.** Read the text, state and stop reasons the commands print, and open
   the screenshot with the Read tool. Printed state proves logic; only a screenshot
   proves graphics.

5. **Clean up.** Revert temporary edits, rebuild, and check `git status`.

## Choosing commands

| Goal | Use |
| --- | --- |
| Reach a tile, door or staircase | `goto X,Y`; `warps` lists the exits |
| Talk to someone | `talkto ID`, with the ID from `info` |
| Read a sign or object | stand beside it, `face DIR`, `talk` |
| Get through dialogue | `talk`; it stops at choices and battles |
| Battle | `fight` to the end, or `fight MOVE TURNS` to look between turns |
| Menus, bag, switching, running, catching | `press` and `shot` |
| Try several branches | `mark NAME`, later `back NAME` |
| Experiment without losing the main game | `-s OTHER "back NAME" ...` |
| Inspect a variable | `read SYMBOL BYTES` (static symbols work too) |

## Nuances

**Saves and checkpoints**
- Savestates hold pointers into the ROM, so any rebuild that changes it invalidates
  `mark`s and the session. The tool refuses them. Carry progress with an in-game save.
- Save in-game: `press START`, move to SAVE, and check with `shot`. The menu gains
  entries as the game progresses, so do not hard-code the position.
- `sav` and `new` only work as the first command.
- Changing a save block's layout also breaks `.sav` files. Start with `new`.

**Timing**
- Menus ignore input for their first few frames. If a press seems lost, `wait 30`
  and retry before suspecting the game.
- A fixed `wait` can land on a fade, giving a black screenshot. Wait longer.
- Holding a direction for a frame or two turns the player; longer walks.
- Random results depend on frame timing: replaying a mark with different waits can
  change encounters, stats and critical hits. Do not assert exact damage.

**Movement**
- Doors open by walking into them. Exit mats and side stairs fire only when a
  direction is pressed while standing on them. `goto` handles both.
- `goto` stops when a battle or script interrupts it. Deal with that, then repeat it.
- NPCs wander, so use `talkto` instead of coordinates.
- Near a map border, objects from the neighbouring map are loaded too, with IDs that
  can repeat. `talkto` considers only the current map.
- `goto` does not surf, cut, use strength or cross maps.

**Dialogue**
- Never mash A blindly: it accepts the nickname prompt and types "AAAAAAAAAA".
  When `talk` reports a choice, answer with `press A` (default) or `press B` (no).
- "Last text" is the string buffer, which keeps old text after a box closes.
- `talk` knows yes/no, multichoice, shop and Start menus. A custom menu needs its
  input task added to `choosing()`.
- "Still busy" usually means a long cutscene: run `talk` again, or `shot`.

**Battles**
- `fight` dismisses text with B, which also declines learning a move or switching.
- The first rival battle and the old man use their own battle controllers. `fight`
  matches any function ending in `HandleInputChooseMove`; keep that suffix when
  adding a controller.
- It does not handle fainted-party selection, an empty PP slot or target choice in
  double battles. It gives up as "stuck"; continue with `press` and `shot`.

**Struct changes**
- The tool looks symbols up in `pokefirered.elf`, so moved variables are fine, but
  field offsets are hard-coded. After changing `ObjectEvent`, `PlayerAvatar`,
  `BattlePokemon`, `Pokemon`, `Main`, `Task`, `MapHeader` or tileset structs, update them.

**Host**
- Needs the `mgba` and `core18` snaps, `gcc` and `arm-none-eabi-nm`. The C shim is
  compiled on first use into `build/playtest/lib`.
- Do not launch the `mgba-qt` window unattended. The shell is not permitted to signal
  the snap, so even `timeout` hangs and the user has to close it.
- BGB runs only Game Boy and Game Boy Color ROMs.
- Audio is not checked.

## New game to first battle

Work in short batches, with a `shot` at each choice:

1. `new`, `wait 1500`, `press START`, then `press A` / `wait 90` through Oak's talk.
2. Name entry: move with the D-pad, `press START` jumps to OK, then `press A`.
3. Bedroom: `talk`, `goto 10,2` (stairs), then `goto 4,8` (front door).
4. Pallet Town: `goto 12,1` triggers Oak. Repeat `talk` until control returns.
5. Lab: `goto 8,5`, `face U`, `talk`, `press A`, `talk`, `press B`, `talk`.
6. `goto 6,8` triggers the rival. `wait 400`, then `fight`. Losing is survivable.
7. `goto 6,12` leaves the lab; Route 1 is north of `12,1`.
