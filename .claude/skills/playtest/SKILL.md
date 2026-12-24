---
name: playtest
description: Build pokefirered and play-test it headlessly as a player (walk, talk, battle, use menus, take screenshots, read game state). Use after changing maps, scripts, text, battle or UI code, or whenever asked to run, play, screenshot or verify the game.
---

# Build, play, verify

`tools/playtest/playtest.py` drives mGBA's core without a window. Run it from the
repository root; `--help` lists every command. Only load the `pokefirered.gba`
built from this repository.

## Expected use: the script does chores, you play the game

This division is deliberate; keep to it when playing and when extending the tool. Runs
should differ from game to game, because the player's choices and the game's luck differ.

- **Script:** mundane, procedural work with an obvious next step, such as walking, getting
  through dialogue, routine battles, healing, training to a level you chose, and menus.
- **You:** decisions that shape the run, such as the starter, who to catch and raise,
  movesets, purchases, TMs, where to go next, when to train and to what level, how to
  approach gym leaders and rivals, and what to do after a loss.

The flow is a loop: check the state (`info`, `shot`), decide, give one command or a short
chain, read why it stopped, decide again. Choose from what this run has shown you, not
from a fixed plan or a previous run's team.

Three rules are built into the tool. Do not work around them:

- **Rival and gym leader battles are yours**, turn by turn (the Champion is the rival too).
  `fight` only prints the state there; act with `fight MOVE`, `switch N` or `use ITEM N`. Each
  call plays one turn and prints a short summary, which is enough to decide on: do not add
  `info` or `shot`. The autopilot plays all other battles, including its own switches.
- **Potions are rationed** in every battle: one per Pokemon, three in total, counting all HP
  medicine. Needing more is a finding about the game's balance, so let the battle be lost.
  LOG.md says when the autopilot wanted more; note it yourself for battles you play.
- **You choose which move to forget.** `learn SLOT` or `learn none` answers the offer. The tool
  only decides an easy swap: an attack of the same type and category (physical or special) as an
  old one, with more power after accuracy, where neither has special mechanics (Bubble to
  Water Gun). It logs those.

When extending `playtest.py`:
- Add a command for a chore that keeps costing steps and that any player would do the same way.
- Do not add scripted routes, story walkthroughs, fixed teams or shopping lists, boss
  strategies, or a command that plays a whole section of the game.
- If a command meets a major decision, make it stop and report instead of choosing.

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
   tools/playtest/playtest.py "sav badge1" info "map 8" shot
   tools/playtest/playtest.py new "wait 1500" shot
   ```

   `sav NAME` and `save NAME` use the current run's folder (see Run folder below).
   Make one with `new "intro NAME RIVAL [GIRL] [HARD]"`, then `save FILE`.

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
| Battle | `fight` is the autopilot; `fight MOVE [TURNS]` to choose yourself |
| New move offered | `learn SLOT` or `learn none` |
| Every trainer in an area | `clear MAP ...`, also for dungeons with several floors |
| Flee, catch | `run`; `catch SPECIES NICKNAME`, or `hunt` and `throw` by hand |
| Teach a TM or HM | `teach TM39 N SLOT`; `flash`; `travel` uses Cut and Flash itself |
| PC, sign, switch | `check X,Y`; `trashcans` for Vermilion Gym |
| Heal | `heal`: at a Pokemon Center, or from the bag inside an unbeaten gym |
| Train | `clear` first; then `gym MAP` for the limit, and `train LEVEL` where wild Pokemon live |
| Keep someone out of the lead | `bench NAME` (HM users, catches you will not raise) |
| New game | `new "intro NAME RIVAL [GIRL] [HARD]"` ends in the bedroom |
| Name something | `type NAME` on the naming screen; `nickname NAME` after a catch |
| Shop | in a Mart: `shop` lists the stock, `buy POTION*4 ANTIDOTE` |
| Items | `bag`; `use POTION 1` in the field or in battle |
| Party order | `lead N` in the field, `switch N` in battle. Walking puts the weakest member first, so prefer names: `lead`, `deposit`, `use ITEM` and `teach` take a species |
| Save in-game | `save [FILE]`, which also exports a .sav |
| Start menu screens | `menu card` (or pokedex, pokemon, bag, option), then `shot` |
| Selling, held items, PC boxes | `press` and `shot` |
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
- The autopilot (`fight`, `travel`, `clear`, `catch`, `train`) switches to a clearly better
  matchup, drinks rationed Potions against trainers and flees hopeless wild battles. It
  judges by types, its own stats and the foe's level and HP bar, never by hidden stats.
  It hands back for a new move and for rivals and gym leaders (see "Expected use").
- Against those, you also choose who replaces a fainted Pokemon, and whether to switch for
  free before the next opponent comes out: `switch N`, or `fight MOVE` to stay in.
- Between battles it cures poison and paralysis from the bag, and puts the lowest-level fit
  Pokemon in the lead, so the team shares experience.
- `clear` finds trainers from the map data, and walks back to heal when the party is worn out
  (in a gym it uses the bag and fights on). It stops after a loss.
  Trainers whose script does more than battle (Mt. Moon's fossil collector, gym leaders,
  rivals) are not listed: use `talkto`, then battle.
- Pressing B during an evolution cancels it. The battle commands press A there.
- The first rival battle and the old man use their own battle controllers. `fight`
  matches any function ending in `HandleInputChooseMove`; keep that suffix when
  adding a controller.
- The best move is the strongest by power, type, accuracy and PP. It never picks
  status moves. In double battles it does not switch.
- If it gives up as "stuck", continue with `press` and `shot`. If a command hangs,
  `kill -USR1 PID` prints where it is; the session is only saved when a command ends.

**Struct changes**
- The tool looks symbols up in `pokefirered.elf`, so moved variables are fine, but
  field offsets are hard-coded. After changing `ObjectEvent`, `PlayerAvatar`,
  `BattlePokemon`, `Pokemon`, `Main`, `Task`, `MapHeader` or tileset structs, update them.
- If `struct BattleMove` has a `split` member (expected at byte 9), it decides whether a
  move is physical or special. Without one, the type does, as in the original game.

**Hard Mode**
- The tool sees the flag: it uses no items in battle, and the grind limit stops at the level cap.
- Losing inside a gym raises that gym's cap to the party's highest level, so the same team can retry.
  A member that passes the cap anywhere else is refused, so check the levels before entering.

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
5. `goto 6,8` triggers the rival. `talk`, then `fight MOVE` each turn. Losing is survivable.
6. `travel ViridianCity_Mart`, `talk` for the parcel, `travel PalletTown_ProfessorOaksLab`,
   `talkto 4` for the Pokedex and five balls.

## Run folder

`record NAME` (say, `2026-12-21-vanilla`) selects `playtests/NAME/` in the repository root.
It is gitignored, and `PLAYTEST_RUNS` or the `RUNS` constant moves it. It holds:

- `saves/`: a .sav for every `save NAME` and `milestone NAME`; load one with `sav NAME`
- `screenshots/`: numbered, from `snap NAME`, `party NAME` and `milestone NAME`
- `LOG.md`: trainer battles, faints, moves and milestones, written automatically with the
  play time; add your own lines with `log TEXT`
- `battles.csv`: one row per battle (foes, turns, Potions, faints, levels before and after),
  for comparing builds
- `calls.tsv`: each tool call with its duration

`build/playtest/` holds only emulator states and scratch files. Sessions other than `main`
write there too, so experiments never reach the run folder.

## Long playthroughs

The objective is to play the game and report back, not to beat it without losing. Losing
battles and whiting out are completely fine: they are results. Never grind, spend, reload or
play over-cautiously just to avoid a loss. After one, log it, decide what a player would do
next, and carry on. Play as a sensible person would, so that the result says something
about the game:

- Follow "Expected use" above: you make the major decisions, and the script does the chores.
  Log each major decision with its reason (`log TEXT`).
- Beat every trainer on each route and in each dungeon and gym (`clear`) before considering
  any grinding.
- **Grinding is limited by the next gym leader's levels.** Choose the gym with `gym MAP`, which
  prints the leader's average and highest level and nothing else about the team.
  - Aim for within one level of the leader's average, and grind only members below that.
  - Grind up to the leader's highest level only after losing to that leader, and never past it.
    `train` and `grind` enforce both limits. Levels gained from trainers are not limited.
  - The tool logs how much was needed (levels, battles, play time, and a total per gym). Add
    the reason with `log`, and give the totals per gym in the report.
- **A gym is one attempt.** Once inside, you stay until you beat the leader or white out, so do
  everything else first: `heal`, shop for healing items, `milestone before-GYM`.
  - The game enforces this where an official guards the exit; keep to it in every gym. The tool
    refuses to `travel` out. Do not walk out with `goto` or `walk` either.
  - `clear GYM` beats the gym's trainers and heals from the bag between them. Use healing items
    liberally there: the Potion ration applies only during a battle. Then `heal` (which also
    uses the bag inside a gym) and `milestone before-LEADER`, and challenge the leader.
  - Officials outside some gyms also limit the party size. Read the number, then deposit
    members at a Pokemon Center's PC (`press` and `shot`).
  - After winning: `snap LEADER-win`, `milestone badgeN`. After whiting out, the whole gym
    attempt starts again; trainers already beaten stay beaten.
- Milestones include the party and Trainer Card screenshots. Add them at new towns and before
  long dungeons.
- When a stretch is hard (a loss, several faints, Potions running out), log what made it so
  and name the last .sav before it, so that the user can load it and judge for themselves.
- Do not use `back` or an older save to undo a loss or a failed catch. Keep them for tool
  failures and say when you used them. Do not read hidden data (enemy party, IVs, hidden
  items); the levels that `gym` prints are the only exception.
- Chain several commands per call and filter the output; allow calls up to 5 minutes, since a
  dungeon can take 3. Use `shot` only for menus, puzzles and visual checks.
- Separate game problems from tool problems, with the trigger and steps to reproduce. Fix a
  tool problem in `playtest.py` once, instead of working around it repeatedly.
