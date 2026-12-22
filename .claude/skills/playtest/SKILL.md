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
   Make one with `new "intro NAME RIVAL [GIRL]"`, then `save FILE`.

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
| Go to another map | `travel MAP` or `travel MAP X,Y` (names as in `data/maps`) |
| Battle | `fight` uses the best move to the end; `fight MOVE TURNS` to look between turns |
| Flee, catch | `run`; `hunt` to find something, weaken it, then `throw` |
| Heal at a Pokemon Center | `heal` |
| Train | stand on a map with wild Pokemon, `grind LEVEL` (heals itself) |
| New move offered | `learn SLOT` forgets that move; `fight` declines |
| New game | `new "intro NAME RIVAL [GIRL]"` ends in the bedroom |
| Name something | `type NAME` on the naming screen; `nickname NAME` after a catch |
| Shop | in a Mart: `shop` lists the stock, `buy POTION*4 ANTIDOTE` |
| Items | `bag`; `use POTION 1` in the field or in battle |
| Party order | `lead N` in the field, `switch N` in battle |
| Save in-game | `save [FILE]`, which also exports a .sav |
| Start menu screens | `menu card` (or pokedex, pokemon, bag, option), then `shot` |
| Selling, TMs, held items, PC | `press` and `shot` |
| Try several branches | `mark NAME`, later `back NAME` |
| Experiment without losing the main game | `-s OTHER "back NAME" ...` |
| Inspect a variable | `read SYMBOL BYTES` (static symbols work too) |

## Nuances

**Saves and checkpoints**
- Savestates hold pointers into the ROM, so any rebuild that changes it invalidates
  `mark`s and the session. The tool refuses them. Carry progress with an in-game save.
- The Start menu remembers its cursor and gains entries, so use `save` and `menu`
  instead of counting presses.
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
- `goto` stays on one map; `travel` crosses them. Neither surfs, cuts or uses strength.
- `travel` fights wild Pokemon and trainers it meets. It hands back for low HP, a new
  move, a loss, new poison, a choice, or a script that turns it back. Read the text,
  act, and repeat it. It mentions item balls it passes; collect them with `talkto ID`.
- Poison hurts at every step and `heal` may be a long walk: use an ANTIDOTE first.
  Going on with one weak, poisoned Pokemon is how the first pilot run whited out.
- It cannot foresee story scripts, such as Saffron's thirsty guards. If a script turns
  you back, travel by waypoints around it (for Saffron, the Underground Paths).
- "No walkable route" is usually true: a Cut tree, an item or a person is in the way.
  In Mt. Moon B2F, for example, you must take a fossil before the exit opens.
- Strange layouts (spinner tiles, ice, teleport mazes, boulders, switches) need
  `map`, `goto`, `walk` and `shot`.

**Dialogue**
- Never mash A blindly: it accepts the nickname prompt and types "AAAAAAAAAA".
  After a catch, `throw` stops there: answer with `nickname NAME`, or `fight` to decline.
  When `talk` reports a choice, answer with `press A` (default) or `press B` (no).
- "Last text" is the string buffer, which keeps old text after a box closes.
- `talk` knows yes/no, multichoice, shop and Start menus. A custom menu needs its
  input task added to `choosing()`.
- "Still busy" usually means a long cutscene: run `talk` again, or `shot`.

**Battles**
- `fight` stops for a new move and when HP falls below 30%; repeat it to carry on.
  It declines the offer to switch, and sends out the highest-level healthy Pokemon
  after a faint.
- Pressing B during an evolution cancels it. The battle commands press A there.
- The first rival battle and the old man use their own battle controllers. `fight`
  matches any function ending in `HandleInputChooseMove`; keep that suffix when
  adding a controller.
- The best move is the strongest by power, type, accuracy and PP. It never picks
  status moves. Double battles are coded for but untested.
- If it gives up as "stuck", continue with `press` and `shot`.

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

1. `new "intro NAME RIVAL"`.
2. Bedroom: `goto 10,2` (stairs), then `goto 4,8` (front door). The PC at 1,1 holds a Potion.
3. Pallet Town: `goto 12,1` triggers Oak. `talk` until control returns.
4. Lab: `talkto 5` (Bulbasaur), `6` (Squirtle) or `7` (Charmander), `press A`, `talk`,
   then `press A`, `wait 60`, `type NAME`, or `press B` for no nickname; `talk`.
5. `goto 6,8` triggers the rival. `talk`, then `fight`. Losing is survivable.
6. `travel ViridianCity_Mart`, `talk` for the parcel, `travel PalletTown_ProfessorOaksLab`,
   `talkto 4` for the Pokedex and five balls.

## Long playthroughs

Play as a sensible person would, so that the result says something about the game:

- Scripts do the legwork; you decide the team, moves, when to train, and what to buy.
- Do not use `back` to undo a loss or a failed catch. Keep it for tool failures and
  say when you used it. Do not read hidden data (enemy party, IVs, hidden items).
- Train to roughly the next gym's level, not far beyond it.
- `save build/playtest/NAME.sav` at each milestone.
- Chain several commands per call, and print little: `shot` only for menus, puzzles
  and visual checks. Text from `talk` is usually enough.
- Keep a short log in `build/playtest/LOG.md` (progress, team, problems found), so
  the run survives a context summary or a new session.
- Separate game problems from tool problems. Fix a tool problem in `playtest.py` once,
  instead of working around it repeatedly.
