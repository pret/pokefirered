#!/usr/bin/env python3
"""Headless play testing for pokefirered, built on the installed mGBA snap.

Usage: playtest.py [-s SESSION] COMMAND [COMMAND ...]

Commands run in order; the session is saved afterwards, so the next call carries
on from the same frame. Quote commands that take an argument ("goto 6,8").

  new                 power on with an empty cartridge save
  sav FILE            continue from an in-game save (use this after a rebuild)
  writesav FILE       export the cartridge save (save in-game first)
  press KEY[*N] ...   tap keys: A B START SELECT UP DOWN LEFT RIGHT L R
  hold KEY[+KEY] N    hold keys for N frames
  wait N              run N frames
  walk DIR[N] ...     walk N tiles, reporting what stops you: "walk U3 L2"
  face DIR            turn without walking
  goto X,Y            path-find to a tile on this map (takes warps)
  talk [N]            press A until the player regains control, a choice
                      appears or a battle starts (max N presses)
  fight [MOVE [N]]    use move 1-4 for N turns. Without arguments the autopilot
                      plays to the end: best move, switches, a few Potions.
                      Rival and gym leader battles go one turn per call: pick
                      a move, `switch` or `use`; plain `fight` shows the state
  run                 flee from a wild battle
  travel MAP [X,Y]    walk to another map, battling on the way; stops for decisions
  heal                walk to the nearest Pokemon Center and heal; inside a gym
                      whose leader is unbeaten, use items from the bag instead
  hunt                walk in the grass here until a wild Pokemon appears
  check X,Y           walk up to a sign, PC or other fixture and press A
  catch SPECIES [NICKNAME [GRASS_LEVEL]]
                      hunt here for a species, weaken it and throw balls
  learn SLOT|none     accept a new move, forgetting move 1-4, or decline it
  throw               throw a ball at a wild Pokemon
  clear MAP ...       fight every trainer on these maps and pick up items in view,
                      healing as needed
  trainers MAP ...    list trainers not beaten yet
  gym MAP|none        aim for this gym: shows how far you may grind for its leader
  train LEVEL [N ...] grind party members (default all) up to LEVEL, here
  bench NAME ...      keep these out of the lead (no names: nobody)
  teach TM39 N [SLOT] teach a TM or HM to member N, forgetting move 1-4
  flash               light up a dark cave with a Pokemon that knows Flash
  trashcans           solve Vermilion Gym's switches from the text on screen
  doors               Silph Co.: open every Card Key door you can reach on this floor
  deposit N|NAME      in a Pokemon Center: put party member N in box 1 (gym party limits)
  withdraw SPECIES    in a Pokemon Center: take a Pokemon back from box 1
  record NAME         start a run folder, playtests/NAME, for the outputs below
  snap NAME           screenshot into the run folder
  party NAME          screenshot of the party screen into the run folder
  milestone NAME      party and Trainer Card screenshots, in-game save and .sav
  log TEXT            add a line to the run's LOG.md
  grind LEVEL         battle wild Pokemon here until the lead reaches LEVEL
  intro NAME RIVAL [GIRL] [HARD]
                      after `new`: play Oak's introduction up to the bedroom, in Normal Mode or Hard Mode
  type NAME           enter a name on the naming screen and confirm it
  nickname NAME       accept an offer to nickname a Pokemon (`fight` or B declines)
  save [FILE]         save in-game, and export the cartridge save to FILE
  time                in-game play time
  bag                 money and items
  menu ENTRY          open pokedex, pokemon, bag, card, save or option from Start
  use ITEM N          use an item on party member N, in the field or in battle
  switch N            in battle, change to party member N and stop at the next turn
  lead N|NAME         move party member N to the front, swapping places
  shop                what the clerk in this Mart sells (you must be in one)
  buy ITEM[*N] ...    buy from the clerk, with _ for spaces: buy POKé_BALL*5
  talkto ID           walk up to an object listed by `info` and talk to it
  info                map, position, party, battle, last text
  map [R]             ASCII view of radius R around the player
  warps               exits on this map
  mark NAME           checkpoint the session
  back NAME           return to a checkpoint
  shot [FILE]         screenshot (default build/playtest/SESSION.png)
  read SYMBOL [N]     hex dump N bytes at a symbol or address
"""
import faulthandler; faulthandler.register(10)  # kill -USR1 shows where it is stuck
import argparse, collections, contextlib, ctypes, hashlib, io, json, os, re, struct, subprocess, sys, time, zlib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, 'build', 'playtest')  # emulator states and scratch files
RUNS = os.environ.get('PLAYTEST_RUNS') or os.path.join(ROOT, 'playtests')  # what a person wants to look at
ROM = os.path.join(ROOT, 'pokefirered.gba')
ELF = os.path.join(ROOT, 'pokefirered.elf')
SNAP = '/snap/mgba/current/usr'
SNAP_LIB = SNAP + '/lib/x86_64-linux-gnu'
CORE18 = '/snap/core18/current/lib/x86_64-linux-gnu'

KEYS = {k: 1 << i for i, k in enumerate('A B SELECT START RIGHT LEFT UP DOWN R L'.split())}
DIRS = {'D': ('DOWN', 0, 1, 1), 'U': ('UP', 0, -1, 2), 'L': ('LEFT', -1, 0, 3), 'R': ('RIGHT', 1, 0, 4)}
LEDGES = {0x38: 'R', 0x39: 'L', 0x3A: 'U', 0x3B: 'D'}
SPINS, STOP_SPIN = {0x54: 'R', 0x55: 'L', 0x56: 'U', 0x57: 'D'}, 0x58  # Rocket Hideout and Viridian Gym arrows
# Behaviors that forbid leaving/entering a tile through the given sides.
WALLS = {0x30: 'R', 0x31: 'L', 0x32: 'U', 0x33: 'D', 0x34: 'UR', 0x35: 'UL', 0x36: 'DR', 0x37: 'DL'}
# Arrow mats and staircases warp only when walked off in this direction.
EXITS = {0x62: 'R', 0x63: 'L', 0x64: 'U', 0x65: 'D', 0x6C: 'R', 0x6D: 'L', 0x6E: 'R', 0x6F: 'L'}
DOORS = (0x60, 0x69)  # leaving one of these walks the player one tile down
WARPS = range(0x60, 0x72)
COUNTER = 0x80
# Moves a player would not use as a plain attack, and moves that cost two turns.
AVOID_EFFECTS = {7, 8, 26, 38, 89, 92, 144, 158, 161, 170}
SLOW_EFFECTS = {39, 75, 80, 145, 151, 155}
LOW_HP = 0.3
HMS = {15, 19, 57, 70, 148, 127, 249, 291}  # cannot be forgotten
CUT = 15
FLASH_ACTION = 18  # its entry in the party menu's list of actions
SUBSTRUCTS = 'GAEM GAME GEAM GEMA GMAE GMEA AGEM AGME AEGM AEMG AMGE AMEG EGAM EGMA EAGM EAMG EMGA EMAG MGAE MGEA MAGE MAEG MEGA MEAG'.split()
POTIONS = {'POTION': 20, 'SUPER POTION': 50, 'FRESH WATER': 50, 'SODA POP': 60, 'LEMONADE': 80, 'HYPER POTION': 200}
HEALERS = {*POTIONS, 'MAX POTION', 'FULL RESTORE', 'MOOMOO MILK', 'ENERGYPOWDER', 'ENERGY ROOT'}
# Healing in battle is rationed, so that a stretch that is too hard shows up as losses.
POTIONS_PER_BATTLE, POTIONS_PER_MON = 3, 1
# Battles that the player, not the autopilot, fights turn by turn.
KEY_CLASSES = ('LEADER', 'RIVAL_EARLY', 'RIVAL_LATE', 'CHAMPION')
# Attacks with at most a side effect. One may replace a weaker one of its type unasked.
PLAIN_EFFECTS = {0, 2, 3, 4, 5, 6, 17, 31, 34, 36, 43, *range(68, 74), 76, 125, 138, 139, 140, 146, 149, 150, 200, 202, 209}
MIN_SWAP_PP = 10  # an attack with fewer PP is a trade-off, so it is never swapped in unasked
OPPOSITE = {'U': 'D', 'D': 'U', 'L': 'R', 'R': 'L'}


def die(msg):
    sys.exit('playtest: ' + msg)


def prepare_library():
    """Build the shim, and expose the two core18 libraries the host lacks."""
    libs = os.path.join(OUT, 'lib')
    os.makedirs(libs, exist_ok=True)
    for name in ('libtinfo.so.5', 'libpcre.so.3'):
        link = os.path.join(libs, name)
        if not os.path.exists(link):
            if os.path.islink(link):
                os.unlink(link)
            os.symlink(os.path.join(CORE18, name), link)
    shim, src = os.path.join(libs, 'shim.so'), os.path.join(HERE, 'shim.c')
    if not os.path.exists(shim) or os.path.getmtime(shim) < os.path.getmtime(src):
        # The snap forgot to package this header; the sibling one is equivalent.
        stub = os.path.join(OUT, 'include', 'mgba-util')
        os.makedirs(stub, exist_ok=True)
        with open(os.path.join(stub, 'dllexports.h'), 'w') as f:
            f.write('#include <mgba/dllexports.h>\n')
        subprocess.run(['gcc', '-O2', '-shared', '-fPIC', '-D_GNU_SOURCE', '-isystem', SNAP + '/include',
                        '-isystem', os.path.dirname(stub), src, '-o', shim,
                        '-L' + SNAP_LIB, '-lmgba', '-Wl,--allow-shlib-undefined'], check=True)
    path = libs + ':' + SNAP_LIB
    if os.environ.get('PLAYTEST_LIBS') != path:  # the loader only reads this at startup
        env = dict(os.environ, PLAYTEST_LIBS=path, LD_LIBRARY_PATH=path)
        os.execve(sys.executable, [sys.executable] + sys.argv, env)
    return ctypes.CDLL(shim)


def load_charmap():
    table = {}
    for line in open(os.path.join(ROOT, 'charmap.txt'), encoding='utf-8'):
        m = re.match(r"'(\\?.)'\s*=\s*([0-9A-F]{2})\s*(@.*)?$", line.strip())
        if m:
            table.setdefault(int(m[2], 16), m[1][-1])
    table.update({0xFE: '\n', 0xFA: '\n', 0xFB: '\n\n'})
    return table


class Game:
    def __init__(self, session):
        if not os.path.exists(ROM) or not os.path.exists(ELF):
            die('no ROM; run `make -j` first')
        self.lib = lib = prepare_library()
        lib.pt_open.restype = lib.pt_pixels.restype = ctypes.c_void_p
        for fn in (lib.pt_load_sav, lib.pt_write_sav, lib.pt_save_state, lib.pt_load_state):
            fn.restype = ctypes.c_bool
            fn.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        lib.pt_run.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int]
        lib.pt_read.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_char_p, ctypes.c_int]
        self.session = session
        self.romhash = hashlib.sha1(open(ROM, 'rb').read()).hexdigest()
        self.sym = {}
        self.copies = collections.defaultdict(set)  # static functions can share a name
        for line in subprocess.check_output(['arm-none-eabi-nm', ELF], text=True).splitlines():
            parts = line.split()
            if len(parts) == 3:
                self.sym.setdefault(parts[2], int(parts[0], 16))
                self.copies[parts[2]].add(int(parts[0], 16))
        self.chars = load_charmap()
        groups = json.load(open(os.path.join(ROOT, 'data/maps/map_groups.json')))
        self.maps = [groups[g] for g in groups['group_order']]
        self.gfx = {}
        for line in open(os.path.join(ROOT, 'include/constants/event_objects.h')):
            m = re.match(r'#define OBJ_EVENT_GFX_(\w+)\s+(\d+)', line)
            if m:
                self.gfx.setdefault(int(m[2]), m[1])
        self.leader_class = int(re.search(r'#define TRAINER_CLASS_LEADER\s+(\d+)', open(os.path.join(ROOT, 'include/constants/trainers.h')).read())[1])
        self.key_classes = {int(m[1]) for m in re.finditer(r'#define TRAINER_CLASS_(?:%s)\s+(\d+)' % '|'.join(KEY_CLASSES),
                                                           open(os.path.join(ROOT, 'include/constants/trainers.h')).read())}
        # The system flags follow the trainer flags, so they move with the number of trainers.
        self.sys_flags = 0x500 + int(re.search(r'#define MAX_TRAINERS_COUNT\s+(\d+)', open(os.path.join(ROOT, 'include/constants/opponents.h')).read())[1])
        # Builds with a physical/special split store it in each move; otherwise the type decides.
        self.split = bool(re.search(r'struct BattleMove\s*\{[^}]*\bsplit;', open(os.path.join(ROOT, 'include/pokemon.h')).read()))
        self.lost = False  # whether the last battle was lost
        self.record = None  # the battle in progress; it is kept with each savestate
        self.last_mon, self.spotted, self.items_seen = None, set(), {}
        self.resting = False  # `grind` and `heal` choose the lead themselves
        self.useless = set()  # (move, foe) pairs seen to have no effect
        self.config = {'bench': []}
        with contextlib.suppress(OSError, ValueError):
            self.config = json.load(open(os.path.join(OUT, session + '.json')))
        self.power_on()

    # --- emulator ---
    def power_on(self):
        self.core = self.lib.pt_open(ROM.encode())
        if not self.core:
            die('mGBA could not open ' + ROM)

    def path(self, name):
        return os.path.join(OUT, name + '.state')

    def save(self, name):
        if not self.lib.pt_save_state(self.core, self.path(name).encode()):
            die('could not save state')
        open(self.path(name) + '.rom', 'w').write(self.romhash)
        with open(self.path(name) + '.battle', 'w') as f:
            json.dump(self.record, f)

    def load(self, name):
        path = self.path(name)
        if not os.path.exists(path):
            die(f'no session or checkpoint "{name}"; begin with `new` or `sav FILE`')
        # Savestates hold raw pointers into the ROM, so they break when it is rebuilt.
        if open(path + '.rom').read() != self.romhash:
            die(f'"{name}" belongs to a different ROM build; begin with `new` or `sav FILE`')
        if not self.lib.pt_load_state(self.core, path.encode()):
            die('could not load ' + path)
        self.record = None
        with contextlib.suppress(OSError, ValueError):
            self.record = json.load(open(path + '.battle')) if self.in_battle() else None

    def run(self, frames, keys=0):
        self.lib.pt_run(self.core, keys, frames)

    def tap(self, key):
        self.run(4, KEYS[key])
        self.run(12)

    def shot(self, path=None):
        path = path or os.path.join(OUT, self.session + '.png')
        self.run(1)
        # Hand-rolled PNG: PIL breaks under the snap's library path.
        data, scale, rows = ctypes.string_at(self.lib.pt_pixels(), 240 * 160 * 4), 3, b''
        for y in range(160):
            row = b''.join(data[i:i + 3] * scale for i in range(y * 960, y * 960 + 960, 4))
            rows += (b'\0' + row) * scale

        def chunk(kind, body):
            return struct.pack('>I', len(body)) + kind + body + struct.pack('>I', zlib.crc32(kind + body))
        with open(path, 'wb') as f:
            f.write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 240 * scale, 160 * scale, 8, 2, 0, 0, 0))
                    + chunk(b'IDAT', zlib.compress(rows)) + chunk(b'IEND', b''))
        print('screenshot:', path)

    # --- memory ---
    def mem(self, where, size, offset=0):
        addr = self.sym[where] if isinstance(where, str) else where
        buf = ctypes.create_string_buffer(size)
        self.lib.pt_read(self.core, addr + offset, buf, size)
        return buf.raw

    def get(self, fmt, where, offset=0):
        values = struct.unpack('<' + fmt, self.mem(where, struct.calcsize('<' + fmt), offset))
        return values[0] if len(values) == 1 else values

    def text(self, raw):
        out, i = '', 0
        while i < len(raw) and raw[i] != 0xFF:
            if raw[i] == 0xFC:  # control code: skip it and its arguments
                i += {4: 5, 0xB: 4, 0x10: 4}.get(raw[i + 1] if i + 1 < len(raw) else 0, 2 if raw[i + 1:i + 2] in (b'\7', b'\x09', b'\x0a', b'\x0f', b'\x15', b'\x16', b'\x17', b'\x18') else 3)
                continue
            out += self.chars.get(raw[i], '?')
            i += 1
        return out

    # --- game state ---
    def in_overworld(self):
        return self.get('I', 'gMain', 4) & ~1 == self.sym['CB2_Overworld']

    def in_battle(self):
        return bool(self.get('B', 'gMain', 0x439) & 2)

    def fading(self):
        return bool(self.get('I', 'gPaletteFade', 4) >> 31)

    def locked(self):
        return bool(self.get('B', 'sLockFieldControls'))

    def free(self):
        return self.in_overworld() and not self.locked() and not self.fading()

    def choosing(self):
        """Name of the menu waiting for a decision, if any."""
        menus = {a: n for n in ('Task_YesNoMenu_HandleInput', 'Task_MultichoiceMenu_HandleInput',
                                'Task_ShopMenu', 'Task_StartMenuHandleInput',
                                'Task_TopMenuHandleInput', 'Task_TopMenu_ItemStorageSubmenu_HandleInput') for a in self.copies[n]}
        for i in range(16):
            func, active = self.get('IB', 'gTasks', i * 40)
            if active and func & ~1 in menus:
                return menus[func & ~1]

    def map_id(self):
        return self.get('bb', self.get('I', 'gSaveBlock1Ptr'), 4)

    def map_name(self, ids):
        try:
            return self.maps[ids[0]][ids[1]]
        except IndexError:
            return str(ids)

    def objects(self):
        for i in range(16):
            raw = self.mem('gObjectEvents', 0x24, i * 0x24)
            if raw[0] & 1:
                x, y = struct.unpack_from('<hh', raw, 0x10)
                yield i, raw, x - 7, y - 7

    def player(self):
        slot = self.get('B', 'gPlayerAvatar', 5)
        raw = self.mem('gObjectEvents', 0x24, slot * 0x24)
        x, y = struct.unpack_from('<hh', raw, 0x10)
        return x - 7, y - 7, ' DULR'[raw[0x18] & 0xF] if raw[0x18] & 0xF < 5 else '?', raw[0xB] & 0xF

    def warp_list(self):
        events = self.get('I', 'gMapHeader', 4)
        count, base = self.get('B', events, 1), self.get('I', events, 8)
        return [self.get('hhBBBB', base, i * 8) for i in range(count)]

    def tile(self, x, y):
        """(collision, elevation, behavior) of a tile, or None off the map."""
        w, h, grid = self.get('iiI', 'VMap')
        x, y = x + 7, y + 7
        if not (0 <= x < w and 0 <= y < h):
            return None
        block = self.get('H', grid, 2 * (x + w * y))
        metatile = block & 0x3FF
        if metatile == 0x3FF:
            return None
        layout = self.get('I', 'gMapHeader')
        tileset = self.get('I', layout, 0x10 if metatile < 640 else 0x14)
        attrs = self.get('I', tileset, 0x14)
        behavior = self.get('I', attrs, 4 * (metatile % 640)) & 0x1FF
        return (block >> 10) & 3, block >> 12, behavior

    # --- playing ---
    def settle(self, limit=600):
        """Run until the player has control again, or something else needs input."""
        for _ in range(limit // 4):
            if self.free() and self.get('B', 'gPlayerAvatar', 3) != 1:
                self.run(4)
                if self.free():
                    return True
            self.run(4)
        return False

    def resume(self):
        """From power-on, choose CONTINUE and skip the quest log recap."""
        for _ in range(200):
            if self.free() and not self.get('B', 'gQuestLogState'):
                self.run(60)
                if self.free() and not self.get('B', 'gQuestLogState'):
                    return
            self.tap('B' if self.in_overworld() else 'A')
            self.run(30)
        print('did not reach the overworld; take a screenshot')

    def step(self, d):
        """Walk one tile. Returns None, or the reason we stopped."""
        if not self.free():
            return 'no control (text, menu, script or battle)'
        key, start, where = KEYS[DIRS[d][0]], self.map_id(), self.player()[:2]
        for _ in range(40):
            self.run(1, key | KEYS['B'])  # B runs once the player has the shoes
            if not self.in_overworld() or self.locked() or self.fading() or self.player()[:2] != where:
                break
        for _ in range(60):
            if self.map_id() != start or not self.free() or self.get('B', 'gPlayerAvatar', 3) != 1:
                break
            self.run(1)
        self.run(2)  # let step-on triggers and encounters start
        last, still, frames = self.player()[:2], 0, 0
        here = self.tile(*last)
        if here and here[2] in SPINS:  # an arrow carries the player on until a stop tile or a wall
            while still < 20 and frames < 1200 and self.map_id() == start and not self.in_battle():
                self.run(1)
                frames += 1
                now = self.player()[:2]
                still, last = (still + 1, last) if now == last else (0, now)
        if self.in_battle():
            return 'battle'
        if self.fading() or not self.in_overworld() or self.locked():
            self.settle(300)
        if self.map_id() != start:
            self.settle()
            return 'entered ' + self.map_name(self.map_id())
        if self.in_battle() or not self.in_overworld():
            return 'battle or full-screen scene'
        if not self.free():
            return 'script or text started'
        if self.player()[:2] == where:
            return 'blocked'

    def walk(self, moves):
        for d, count in moves:
            for done in range(count):
                why = self.step(d)
                if why:
                    print(f'stopped at {d} {done + 1}/{count}: {why}')
                    return why

    def find_path(self, goal):
        x, y, _, elev = self.player()
        blocked = {(ox, oy) for i, raw, ox, oy in self.objects() if not raw[2] & 1 and not raw[1] & 0x20}
        warps = {(w[0], w[1]) for w in self.warp_list()}
        start = (x, y, elev)
        came, queue, cache = {start: None}, collections.deque([start]), {}

        def look(x, y):
            if (x, y) not in cache:
                cache[x, y] = self.tile(x, y)
            return cache[x, y]

        while queue:
            node = queue.popleft()
            x, y, elev = node
            if (x, y) == goal:
                path = []
                while came[node]:
                    node, d = came[node]
                    path.append(d)
                return path[::-1]
            here = look(x, y)
            for d, (_, dx, dy, _) in DIRS.items():
                nx, ny = x + dx, y + dy
                there = look(nx, ny)
                if not there or d in WALLS.get(here[2] if here else 0, ''):
                    continue
                if OPPOSITE[d] in WALLS.get(there[2], ''):
                    continue
                target = (nx, ny) == goal
                if LEDGES.get(there[2]) == d:
                    nx, ny = nx + dx, ny + dy
                    there = look(nx, ny)
                    if not there or there[0]:
                        continue
                elif there[0] and not (target and (nx, ny) in warps):
                    continue
                elif elev and there[1] not in (0, 15, elev) and not target:
                    continue
                if (nx, ny) in blocked or ((nx, ny) in warps and (nx, ny) != goal):
                    continue
                new = (nx, ny, elev if there[1] == 15 else there[1])
                if new not in came:
                    came[new] = (node, d)
                    queue.append(new)

    def goto(self, goal):
        for _ in range(400):  # re-plan every step: NPCs wander
            if self.player()[:2] == goal:
                d = EXITS.get(self.tile(*goal)[2]) if goal in [w[:2] for w in self.warp_list()] else None
                if d:
                    print(self.step(d))
                return
            path = self.find_path(goal)
            if not path:
                return print(f'no path from {self.player()[:2]} to {goal}')
            why = self.step(path[0])
            if why and why != 'blocked':
                return print(f'stopped at {self.player()[:2]}: {why}')
        print('gave up at', self.player()[:2])

    def face(self, d):
        self.run(16)  # a player still finishing a step would walk instead of turning
        for _ in range(20):
            if self.player()[2] == d:
                break
            self.run(1, KEYS[DIRS[d][0]])
        self.run(16)
        return self.player()[2] == d

    def check(self, spot):
        home = self.map_id()
        beside = {(spot[0] - dx, spot[1] - dy): d for d, (_, dx, dy, _) in DIRS.items()}
        if self.follow(lambda ids, x, y, _: ids == home and (x, y) in beside, f'{spot}'):
            self.face(beside[self.player()[:2]])
            self.talk(200)

    def approach(self, local_id):
        """Walk close enough to one of this map's objects for the game to load it."""
        home, save = self.map_id(), self.get('I', 'gSaveBlock1Ptr')
        for i in range(self.get('B', self.get('I', 'gMapHeader', 4))):
            if self.get('B', save, 0x8E0 + i * 24) == local_id:
                ox, oy = self.get('hh', save, 0x8E0 + i * 24 + 4)
                return self.follow(lambda ids, x, y, _: ids == home and abs(x - ox) + abs(y - oy) <= 3, f'object {local_id}') or None
        return False

    def talkto(self, local_id):
        near = False
        for _ in range(200):
            spot = next(((x, y) for _, raw, x, y in self.objects()
                         if raw[8] == local_id and (raw[10], raw[9]) == self.map_id() and not raw[2] & 1), None)
            if not spot and not near:
                near = True
                there = self.approach(local_id)
                if there:
                    continue
                if there is None:  # interrupted on the way, which has been explained
                    return
            if not spot:
                return print('no such object on this map now')
            x, y = self.player()[:2]
            paths = []
            for d, (_, dx, dy, _) in DIRS.items():
                if (x + dx, y + dy) == spot:
                    if self.face(d):
                        self.talk(200)
                        if self.last_talk:
                            return
                    break
                reach = 1
                if (self.tile(spot[0] - dx, spot[1] - dy) or (0, 0, 0))[2] == COUNTER:
                    reach = 2  # shop and nurse desks are spoken across
                    if (x + 2 * dx, y + 2 * dy) == spot and self.face(d):
                        self.talk(200)
                        if self.last_talk:
                            return
                        break
                path = self.find_path((spot[0] - reach * dx, spot[1] - reach * dy))
                if path:
                    paths.append(path)
            else:
                if not paths:
                    return print('no path to object', local_id)
                why = self.step(min(paths, key=len)[0])
                if why and why != 'blocked':
                    return print(f'stopped at {self.player()[:2]}: {why}')
        print('could not catch object', local_id)

    def talk(self, limit):
        self.last_talk = False  # whether anything actually responded
        seen = self.text(self.mem('gStringVar4', 1000)) if self.locked() else None
        for n in range(limit + 1):
            if self.choosing():
                self.run(20)  # menus ignore input for their first few frames
                print('  waiting for a choice:', self.choosing())
                return 'choice'
            self.tap('A')
            self.run(20)
            if not self.in_overworld():
                self.await_battle()
            if self.in_battle():
                print('battle started')
                return 'battle'
            if not self.in_overworld():
                print('left the overworld screen')
                return 'left'
            text = self.text(self.mem('gStringVar4', 1000))
            self.last_talk |= self.locked()
            if self.locked() and text != seen:
                seen = text
                print('  |', text.strip().replace('\n', '\n  | '))
            if self.free():
                return 'free'
        print('still busy after', limit, 'presses (long cutscene?)')
        return 'busy'

    def await_battle(self):
        """Sit out the transition into a battle, during which neither screen is up."""
        for _ in range(75):
            if self.in_battle() or self.free():
                break
            self.run(4)
        return self.in_battle()

    def cursor_to(self, symbol, slot, battler=0):
        """Move a 2x2 battle menu cursor (0 1 / 2 3)."""
        for bit, back, forward in ((1, 'LEFT', 'RIGHT'), (2, 'UP', 'DOWN')):
            if (self.get('B', symbol, battler) ^ slot) & bit:
                self.tap(forward if slot & bit else back)
        return self.get('B', symbol, battler) == slot

    def battler(self, i):
        raw = self.mem('gBattleMons', 0x58, i * 0x58)
        hp, level, _, top = struct.unpack_from('<HBBH', raw, 0x28)
        return dict(name=self.text(raw[0x30:0x3B]), hp=hp, top=top, level=level, pp=raw[0x24:0x28],
                    moves=struct.unpack_from('<4H', raw, 0xC), types=set(raw[0x21:0x23]),
                    attack=struct.unpack_from('<H', raw, 2)[0], special=struct.unpack_from('<H', raw, 8)[0],
                    defense=struct.unpack_from('<H', raw, 4)[0], spdef=struct.unpack_from('<H', raw, 10)[0])

    def versus(self, kind, types):
        """Type effectiveness, as on any type chart."""
        if not hasattr(self, 'chart'):
            raw = self.mem('gTypeEffectiveness', 336)
            self.chart = [raw[i:i + 3] for i in range(0, 336, 3)]
        out = 1
        for a, d, times in self.chart:
            if a == 0xFF:
                break
            if a == kind and d in types:
                out *= times / 10
        return out

    def mon(self, i):
        """A party member in the same form as battler(): what its summary screen shows."""
        raw = self.mem('gPlayerParty', 100, i * 100)
        pid, owner = struct.unpack_from('<II', raw)
        data = struct.pack('<12I', *(w ^ pid ^ owner for w in struct.unpack_from('<12I', raw, 32)))
        at = {k: 12 * n for n, k in enumerate(SUBSTRUCTS[pid % 24])}
        species, held = struct.unpack_from('<HH', data, at['G'])
        level, _, hp, top, attack, defense, _, special, spdef = struct.unpack_from('<BBHHHHHHH', raw, 84)
        return dict(key=raw[:8], name=self.text(raw[8:18]), species=species, held=held, level=level, hp=hp, top=top,
                    moves=struct.unpack_from('<4H', data, at['A']), pp=data[at['A'] + 8:at['A'] + 12],
                    types=set(self.mem('gSpeciesInfo', 2, species * 28 + 6)), status=self.status(raw),
                    attack=attack, defense=defense, special=special, spdef=spdef)

    def box_name(self, i):
        """The name shown for box 1 slot i, or '' if empty."""
        raw = self.mem(self.get('I', 'gPokemonStoragePtr') + 4 + i * 80, 20)
        return self.text(raw[8:18]) if struct.unpack_from('<I', raw)[0] else ''

    def physical(self, move):
        effect, power, kind, *_, split = self.mem('gBattleMoves', 10, move * 12)
        return split == 0 if self.split else kind < 9

    def move_name(self, move):
        return self.text(self.mem('gMoveNames', 13, move * 13))

    def odds(self, me, foe, share=1.0):
        """How many of our turns the foe needs to beat us, over how many we need to beat it.

        The foe is taken as an average Pokemon of its level: its real stats are hidden.
        """
        stat, health = 1.45 * foe['level'] + 5, 2.35 * foe['level'] + 10
        base = 2 * me['level'] / 5 + 2
        slot = self.best_move(me, foe)
        if slot is None:
            return 0, 99
        effect, power, kind, accuracy = self.mem('gBattleMoves', 4, me['moves'][slot] * 12)
        ours = (40 if power == 1 else power) * {29: 3, 44: 2}.get(effect, 1) * (0.5 if effect in SLOW_EFFECTS else 1)
        ours = (base * ours * (me['attack'] if self.physical(me['moves'][slot]) else me['special']) / stat / 50 + 2) \
            * (1.5 if kind in me['types'] else 1) * self.versus(kind, foe['types']) * (accuracy or 100) / 100
        theirs = max((((2 * foe['level'] / 5 + 2) * min(25 + foe['level'], 60) * stat
                       / (min(me['defense'], me['spdef']) if self.split else me['defense'] if kind < 9 else me['spdef']) / 50 + 2) * 1.5 * self.versus(kind, me['types'])
                      for kind in foe['types']), default=1)
        theirs = max(theirs, (2 * foe['level'] / 5 + 2) * 40 * stat / me['defense'] / 50 + 2)
        kill = max(1, -(-health * share // max(ours, 0.1)))
        return me['hp'] / theirs / kill, kill

    def bench_options(self, foe, share, active):
        """Healthy party members other than the active ones, best matchup first."""
        mons = [self.mon(i) for i in range(len(self.party()))]
        fit = [m for m in mons if m['hp'] and m['key'] not in active]
        rated = []
        for m in fit:
            rate, kill = self.odds(m, foe, share)
            rated.append((rate * (kill * 1.0) / (kill + 1), m))  # coming in costs a turn
        return sorted(rated, key=lambda v: -v[0])

    def best_move(self, me, foe):
        """Strongest usable attack, judged only by what the player can see."""
        best = (0, None)
        for slot, move in enumerate(me['moves']):
            if not move or not me['pp'][slot]:
                continue
            effect, power, kind, accuracy = self.mem('gBattleMoves', 4, move * 12)
            if not power or effect in AVOID_EFFECTS:
                continue
            if (move, foe['name']) in self.useless:
                continue
            score = (40 if power == 1 else power) * (accuracy or 100) * {29: 3, 44: 2}.get(effect, 1)
            score *= (me['attack'] if self.physical(move) else me['special']) * (1.5 if kind in me['types'] else 1)
            score *= 0.5 if effect in SLOW_EFFECTS else 1
            score *= self.versus(kind, foe['types'])
            best = max(best, (score, slot), key=lambda v: v[0])
        return best[1]

    @staticmethod
    def status(raw):
        bits = struct.unpack_from('<I', raw, 80)[0]
        return next((n for mask, n in ((7, 'asleep'), (0x88, 'poisoned'), (0x10, 'burned'), (0x20, 'frozen'), (0x40, 'paralyzed')) if bits & mask), '')

    def party(self):
        mons = []
        for i in range(min(self.get('B', 'gPlayerPartyCount'), 6)):
            raw = self.mem('gPlayerParty', 100, i * 100)
            level, _, hp, top = struct.unpack_from('<BBHH', raw, 84)
            mons.append(dict(name=self.text(raw[8:18]), level=level, hp=hp, top=top, status=self.status(raw)))
        return mons

    def lead(self):
        return next((m for m in self.party() if m['hp']), None)

    def callback(self, name):
        return self.get('I', 'gMain', 4) & ~1 == self.sym[name]

    def send_next(self, foe=None, key=None):
        """In the forced party menu, send out one Pokemon, or the healthy one with the best odds."""
        self.run(30)
        mons = self.party()
        in_play = 2 if self.get('I', 'gBattleTypeFlags') & 1 else 1
        fit = [i for i, m in enumerate(mons) if m['hp'] and i >= in_play]
        if not fit:
            return False
        want = self.menu_slot(key) if key else max(fit, key=lambda i: self.odds(self.mon(i), foe)[0] if foe else mons[i]['level'])
        if want not in fit:
            return False
        for _ in range(12):
            if self.get('b', 'gPartyMenu', 9) == want:
                break
            self.tap('DOWN')
            self.run(8)  # presses with no frames between them are lost
        if self.get('b', 'gPartyMenu', 9) != want:
            return False
        self.tap('A')
        self.run(20)
        self.tap('A')
        self.run(90)
        return True

    @staticmethod
    def asks(text):
        """Whether battle text is a question the player should answer."""
        text = text.replace('\n', ' ')
        return 'trying to learn' in text or 'Give a nickname' in text

    def learning(self):
        if self.callback('CB2_EvolutionSceneUpdate'):
            return self.evolution_key() == 'B'
        return any('trying to learn' in self.text(self.mem(b, 300)).replace('\n', ' ')
                   for b in ('gDisplayedStringBattle', 'gStringVar4'))

    def dismiss(self, answered=False):
        """Clear text after a battle. False if something needs a decision."""
        asked = lambda: self.text(self.mem('gStringVar4', 60)) + self.text(self.mem('gDisplayedStringBattle', 60))
        seen, handled = self.text(self.mem('gStringVar4', 1000)), asked() if answered else None
        for _ in range(250):
            if self.in_battle():
                return True  # the next trainer was already waiting
            evolving = self.callback('CB2_EvolutionSceneUpdate')
            text = self.text(self.mem('gStringVar4', 1000))
            if self.in_overworld() and self.locked() and text != seen:
                seen = text
                print('  |', text.strip().replace('\n', '\n  | '))
            if self.free():
                self.run(8)
                if self.free():
                    return True
            if evolving and self.learning():
                if asked() != handled:
                    handled = asked()
                    if not self.answer_learning():
                        return False
            if self.choosing():
                return False
            self.tap(self.evolution_key() if evolving else 'B')
            self.run(20)
        return False

    def evolution_key(self):
        """B would cancel an evolution, but it is also what declines a new move during one.

        The battle text buffer keeps the last battle's lines, so the evolution task's own state
        decides: B only while it is replacing a move (a stale "trying to learn" used to cancel).
        """
        i = self.task('Task_EvolutionScene')
        if i is None:
            return 'A'
        state = self.get('h', 'gTasks', i * 40 + 8)  # tState, data[0]
        if state != 22:  # EVOSTATE_REPLACE_MOVE
            return 'A'
        text = self.text(self.mem('gDisplayedStringBattle', 300)).replace('\n', ' ')
        return 'A' if 'Stop learning' in text else 'B'  # B declines the move; A confirms giving up

    def hard_mode(self):
        return bool(self.flag(self.sys_flags + 0x2B))

    def potion_refused(self, key):
        """Why the ration forbids another Potion for this Pokemon in this battle, or None."""
        used = (self.record or {}).get('potions', {})
        if self.hard_mode():
            return 'Hard Mode allows no items in battle'
        if sum(used.values()) >= POTIONS_PER_BATTLE:
            return f'{POTIONS_PER_BATTLE} Potions were used in this battle'
        if used.get(key.hex(), 0) >= POTIONS_PER_MON:
            return 'this Pokemon already had its Potion in this battle'

    def decide(self, me, foe, wild, state):
        """What the autopilot does this turn: attack, run, switch or drink a Potion."""
        share = foe['hp'] / max(foe['top'], 1)  # the bar on screen
        rate, kill = self.odds(me, foe, share)
        low = me['hp'] <= me['top'] * LOW_HP
        active = [self.key_of(self.get('H', 'gBattlerPartyIndexes'))]
        options = self.bench_options(foe, share, active)
        best, other = options[0] if options else (0, None)
        if kill == 1 and rate >= 1 or kill == 1 and not other:
            return 'attack', None
        if state.get('trapped'):
            other = None
        if state['switches'] < 1 and other and other['hp'] > other['top'] * 0.4 and best > 1.5 * rate and (rate < 1.2 or low):
            return 'switch', other
        if wild:
            flags = self.get('I', 'gBattleTypeFlags')
            if flags & (1 << 15) and flags & (1 << 13):  # the Tower's unveiled ghost: fleeing only repeats it
                return 'attack', None
            return ('run', None) if low or rate < 0.5 else ('attack', None)
        if low and not state.get('no potion'):
            gap, stock = me['top'] - me['hp'], dict(self.pockets()[1]['items'])
            have = sorted((v, n) for n, v in POTIONS.items() if n in stock)
            pick = next(((v, n) for v, n in have if v >= gap), have[-1] if have else None)
            if pick:
                healed = dict(me, hp=min(me['top'], me['hp'] + pick[0]))
                if self.odds(healed, foe, share)[0] > max(rate * 1.5, 0.7):
                    if not self.potion_refused(active[0]):
                        return 'potion', pick[1]
                    if me['name'] not in self.record['short']:
                        self.record['short'].append(me['name'])  # worth knowing when judging the difficulty
        if low and state['switches'] < 2 and other and other['hp'] > other['top'] * 0.4 and best > rate:
            return 'switch', other
        return 'attack', None

    def easy_swap(self, mon, new):
        """Slot of an attack that the new one plainly improves on, or None if it is a real choice.

        Same type, both physical or both special, no special mechanics on either side, and
        more power after accuracy.
        """
        def rate(move):
            effect, power, kind, accuracy, pp = self.mem('gBattleMoves', 5, move * 12)
            return (kind, self.physical(move)), power * (accuracy or 100), effect in PLAIN_EFFECTS and power > 1, pp
        kind, worth, plain, pp = rate(new)
        if not plain or pp < MIN_SWAP_PP or new in HMS:  # an HM could never be forgotten again
            return None
        weaker = []
        for slot, move in enumerate(mon['moves']):
            if move and move not in HMS:
                old_kind, old_worth, old_plain, _ = rate(move)
                if old_plain and old_kind == kind and old_worth < worth:
                    weaker.append((old_worth, slot))
        return min(weaker)[1] if weaker else None

    def describe(self, move):
        """A move as its summary screen shows it."""
        _, power, kind, accuracy, pp = self.mem('gBattleMoves', 5, move * 12)
        name = self.text(self.mem('gTypeNames', 7, kind * 7))
        if self.split and power:
            name += ' physical' if self.physical(move) else ' special'
        return f"{self.move_name(move)} ({name}, power {power or '-'}, accuracy {accuracy or '-'}, PP {pp})"

    def answer_learning(self):
        """Take a move offered in battle or by an evolution if that is an easy swap. False leaves it to the player."""
        text = next((t for t in (self.text(self.mem(b, 300)).replace('\n', ' ') for b in ('gDisplayedStringBattle', 'gStringVar4'))
                     if 'trying to learn' in t), '')
        mon = next((m for m in (self.mon(i) for i in range(len(self.party()))) if text.startswith(m['name'] + ' is')), None)
        if not mon:
            return False
        new = self.get('H', 'gMoveToLearn')
        slot = self.easy_swap(mon, new)
        if slot is None:
            print(f"  {mon['name']} L{mon['level']} could learn {self.describe(new)}")
            for i, move in enumerate(mon['moves']):
                print(f'    {i + 1}: {self.describe(move)}')
            print('  your decision: `learn SLOT` or `learn none`')
            return False
        self.note(f"{mon['name']} L{mon['level']}: {self.move_name(new)} replaces {self.move_name(mon['moves'][slot])} (easy swap)")
        return self.pick_forgotten(slot)

    def key_battle(self):
        """Whether this is a rival or gym leader."""
        return bool(self.get('I', 'gBattleTypeFlags') & 8) \
            and self.get('B', 'gTrainers', self.get('H', 'gTrainerBattleOpponent_A') * 40 + 1) in self.key_classes

    def brief(self):
        """The battle in a few lines, with only what the screens show."""
        used = (self.record or {}).get('potions', {})
        state = lambda i: self.status(self.mem('gBattleMons', 4, i * 0x58 + 0x4C).rjust(84, b'\0'))
        double = self.get('I', 'gBattleTypeFlags') & 1
        me, foes = self.battler(0), [(i, self.battler(i)) for i in ((1, 3) if double else (1,))]
        print(f"turn {(self.record or {}).get('turns', 0) + 1}: {me['name']} L{me['level']} HP {me['hp']}/{me['top']} {state(0)}".rstrip(),
              *(f"{f['name']} L{f['level']} HP {-(-f['hp'] * 100 // max(1, f['top']))}% {state(i)}".rstrip() for i, f in foes), sep=' | ')
        moves = []
        for n, move in enumerate(me['moves']):
            if move:
                power, kind = self.mem('gBattleMoves', 2, move * 12 + 1)
                moves.append(f"{n + 1} {self.move_name(move)}"
                             + (f" {power} x{self.versus(kind, foes[0][1]['types']):g}" if power else '') + f" PP{me['pp'][n]}")
        print('  moves:', ', '.join(moves))
        self.bench()
        if sum(used.values()):
            print(f'  Potions used: {sum(used.values())}/{POTIONS_PER_BATTLE}')

    def bench(self):
        print('  party:', ', '.join(f"{i + 1} {m['name']} L{m['level']} {m['hp']}/{m['top']} {m['status']}".rstrip()
                                    for i, m in enumerate(self.party())))

    def fight(self, slot=None, turns=-1, quiet=False, answered=False):
        """Play a battle; slot None picks the best move. Returns how it ended.

        Without a slot or turns this is the autopilot, except against rivals and gym leaders.
        Text is dismissed with B, which also declines to switch. answered: the player has
        just dealt with the question on screen.
        """
        if not self.await_battle():
            print('not in a battle')
            return 'none'
        # The first rival battle and the old man each have their own controller.
        move_menus = {a for name, addrs in self.copies.items() if name.endswith('HandleInputChooseMove') for a in addrs}
        flags = self.get('I', 'gBattleTypeFlags')
        ours = (0, 2) if flags & 1 else (0,)
        seen = self.text(self.mem('gDisplayedStringBattle', 300)).strip()
        answered = seen if answered else None
        if 'nickname' not in seen:
            seen = None  # otherwise the prompt was just answered; do not stop on it again
        idle, foe, me = 0, None, None
        wild, state = not flags & 8, dict(switches=0, against=None)
        mine = self.key_battle()  # for the player to fight
        auto = slot is None and turns < 0 and not mine
        if mine and slot != 'run':
            if slot is not None and 'about to use' in self.text(self.mem('gDisplayedStringBattle', 300)).replace('\n', ' '):
                answered = self.text(self.mem('gDisplayedStringBattle', 300)).strip()  # attacking means not switching
            turns = 0 if slot is None else 1
        self.record = record = self.record or dict(
            who='wild' if wild else 'a trainer', foes=[], turns=0, potions={}, short=[],
            start=[(m['name'], m['level'], m['hp']) for m in self.party()])

        def stop(why):
            print('  your decision:', why)
            return 'stopped'

        rounds = 0
        while idle < 150 and rounds < 500:  # give up when the text stops changing, or keeps cycling
            idle += 1
            rounds += 1
            if not self.in_battle():
                outcome = self.get('B', 'gBattleOutcome')
                result = {1: 'won', 2: 'lost', 3: 'drew', 4: 'ran', 5: 'ran', 6: 'ran', 7: 'caught', 10: 'ran'}.get(outcome, str(outcome))  # 5/6/10: a wild Abra teleported away
                self.lost = result == 'lost'
                opponent = self.get('H', 'gTrainerBattleOpponent_A')
                if self.lost and mine and opponent not in self.config.setdefault('lost to', []):
                    self.config['lost to'].append(opponent)
                    self.keep_config()
                if not record.get('reported'):
                    self.report_battle(result, record)
                self.record = None
                done = self.dismiss()
                left = self.lead()
                versus = f" against {foe['name']} L{foe['level']}" if foe else ''
                print(f'battle over: {result}{versus}', f"({left['name']} L{left['level']} HP {left['hp']}/{left['top']}{' ' + left['status'] if left['status'] else ''})" if left else '')
                self.last_mon = me
                return result if done else stop('text, a menu or a new move after the battle; see `info` and `shot`')
            text = self.text(self.mem('gDisplayedStringBattle', 300)).strip()
            if text != seen:
                seen = text
                idle = 0
                if not quiet and ' ' in text and not text.startswith(('TYPE/', 'What will')):  # skip menu labels
                    print('  |', text.replace('\n', ' / '))
                if ' used' in text.replace('\n', ' ') or 'sent out' in text.replace('\n', ' '):
                    state.update(tried=None, refused=set())
                if 'prevents' in text or 'can’t escape' in text.replace('\n', ' ').lower():
                    state['trapped'] = True
                if 'would like' in text:
                    record['who'] = text.split('would like')[0].replace('\n', ' ').strip()
                if "doesn’t affect" in text and foe and me and 'pick' in state:
                    self.useless.add((me['moves'][state['pick']], foe['name']))
                if 'trying to learn' in text.replace('\n', ' '):
                    if text != answered:
                        answered = text
                        if not self.answer_learning():
                            return 'stopped'
                    continue
                if mine and not flags & 1 and 'about to use' in text.replace('\n', ' ') and text != answered:
                    self.bench()
                    return stop('`switch N` for free now, or `fight MOVE` to stay in')
                if auto and not flags & 1 and 'about to use' in text:
                    coming = self.foe_from(text, foe)
                    ahead = self.mon(self.get('H', 'gBattlerPartyIndexes'))
                    better = self.bench_options(coming, 1, [ahead['key']]) if coming else []
                    if better and ahead['hp'] and better[0][0] > 1.5 * self.odds(ahead, coming)[0] and self.odds(ahead, coming)[0] < 1.5:
                        foe = coming
                        self.tap('A')
                        self.until(lambda: self.callback('CB2_UpdatePartyMenu') and not self.fading(), 300)
                        continue
                if self.asks(text):
                    return stop(text.replace('\n', ' '))
            if self.callback('CB2_EvolutionSceneUpdate'):
                self.tap(self.evolution_key())
                self.run(20)
                continue
            if self.callback('CB2_UpdatePartyMenu') and not self.fading():
                if mine and sum(m['hp'] > 0 for m in self.party()[1:]) > 1:
                    self.run(30)
                    self.bench()
                    return stop('who comes next? `switch N`')
                if not self.send_next(foe):
                    return stop('party menu')
                continue
            if text.startswith(('Use next', 'Stop learning')):  # B would mean no
                self.tap('A')
                self.run(20)
                continue
            for i in ours:
                func = self.get('I', 'gBattlerControllerFuncs', i * 4) & ~1
                if func in self.copies['HandleInputChooseAction']:
                    if turns == 0:
                        self.brief()
                        return 'turns'
                    me = self.battler(i)
                    foe = next((f for f in map(self.battler, (1, 3)[:len(ours)]) if f['hp']), self.battler(1))
                    label = f"{foe['name']} L{foe['level']}"
                    if label != state['against']:
                        state.update(switches=0, against=label)
                    which = self.get('H', 'gBattlerPartyIndexes', 2)
                    if record.get('against') != which:
                        record['against'] = which
                        record['foes'].append(label)
                    record['turns'] += 1
                    rounds = rounds if record['turns'] > 80 else 0
                    choice = 'attack'
                    if auto and len(ours) == 1 and not (state.get('trapped') and wild):
                        choice, detail = self.decide(me, foe, wild, state)
                    if choice == 'switch':
                        state['switches'] += 1
                        if not quiet:
                            print(f"  > switching to {detail['name']}")
                        if self.do_switch(detail['key']) is False:
                            state['trapped'] = True
                        break
                    if choice == 'potion':
                        if not quiet:
                            print(f'  > using {detail}')
                        if not self.do_item(detail, self.key_of(self.get('H', 'gBattlerPartyIndexes'))):
                            state['no potion'] = True  # do not try for ever
                        break
                    if slot == 'run' and state.get('trapped'):  # Bind, Wrap, Mean Look: fleeing never works
                        slot = None
                    flee = slot == 'run' or choice == 'run'
                    if self.cursor_to('gActionSelectionCursor', 3 if flee else 0, i):
                        self.tap('A')
                        self.run(30)  # a stray B while the move menu opens would cancel it
                elif func in move_menus:
                    me = self.battler(i)
                    foe = next((f for f in map(self.battler, (1, 3)[:len(ours)]) if f['hp']), self.battler(1))
                    if state.get('tried') is not None:  # still asked: that one is disabled or blocked
                        state.setdefault('refused', set()).add(state['tried'])
                    left = dict(me, pp=[0 if n in state.get('refused', ()) else v for n, v in enumerate(me['pp'])])
                    pick = self.best_move(left, foe) if slot is None else slot
                    if pick is None and auto:  # nothing useful: a status move, or Struggle
                        pick = next((n for n in range(4) if me['moves'][n] and left['pp'][n]), 0)
                    if pick is None:
                        self.tap('B')
                        return stop(f"no useful attack against {foe['name']}")
                    if slot is not None and slot in state.get('refused', ()):
                        self.tap('B')
                        return stop('that move cannot be used now')
                    if not me['pp'][pick] and not auto:
                        self.tap('B')
                        return stop('that move has no PP left')
                    if self.cursor_to('gMoveSelectionCursor', pick, i):
                        self.tap('A')
                        state['pick'] = state['tried'] = pick
                        self.run(20)
                        turns -= 1
                elif func in self.copies['HandleInputChooseTarget']:
                    self.tap('A')
                else:
                    continue
                break
            else:
                self.tap('B')
            self.run(10)
        print('stuck; take a screenshot')
        return 'stopped'

    # --- travelling ---
    def load_map(self, ids):
        """Read any map from the ROM, or the live copy of the current one."""
        live = ids == self.map_id()
        header = self.sym['gMapHeader'] if live else self.get('I', self.get('I', 'gMapGroups', ids[0] * 4), ids[1] * 4)
        layout, events, _, links = self.get('4I', header)
        w, h, _, grid, first, second = self.get('6I', layout)
        if live:
            full, _, grid = self.get('iiI', 'VMap')
            rows = [self.get(f'{w}H', grid, 2 * (7 + full * (y + 7))) for y in range(h)]
        else:
            rows = [self.get(f'{w}H', grid, 2 * w * y) for y in range(h)]
        rows = [r if isinstance(r, tuple) else (r,) for r in rows]
        attrs = self.get('640I', self.get('I', first, 0x14)) + self.get('384I', self.get('I', second, 0x14))
        count, objects, warp_count = self.get('B', events), self.get('I', events, 4), self.get('B', events, 1)
        warps = [self.get('hhBBBB', self.get('I', events, 8), i * 8) for i in range(warp_count)]
        joined = []
        if links:
            n, base = self.get('iI', links)
            joined = [self.get('BxxxiBB', base, i * 12) for i in range(n)]
        # Standing objects block the way, unless a story flag has removed them.
        save = self.get('I', 'gSaveBlock1Ptr')
        blocked = set()
        loaded = {raw[8]: (x, y) for _, raw, x, y in self.objects()
                  if (raw[10], raw[9]) == ids and not raw[2] & 1 and not raw[1] & 0x20} if live else {}
        for i in range(count):
            raw = self.mem(save + 0x8E0 if live else objects, 24, i * 24)
            x, y, flag = *struct.unpack_from('<hh', raw, 4), struct.unpack_from('<H', raw, 20)[0]
            hidden = flag and self.flag(flag)
            stands = raw[9] <= 1 or 7 <= raw[9] <= 0x18
            if raw[2] != 0xFF and raw[0] not in loaded and not hidden and stands:
                if self.gfx.get(raw[1]) != 'CUT_TREE' or not self.can_cut():
                    blocked.add((x, y))
        trees = {raw[8] for _, raw, _, _ in self.objects() if self.gfx.get(raw[5]) == 'CUT_TREE'} if self.can_cut() else ()
        blocked.update(spot for i, spot in loaded.items() if i not in trees)
        return dict(w=w, h=h, rows=rows, attrs=attrs, links=joined, blocked=blocked,
                    warps={(x, y): (group, num, warp) for x, y, _, warp, num, group in warps}, warp_list=warps)

    def plan(self, goal, avoid=()):
        """Shortest route from here, over any number of maps, to a tile where goal(ids, x, y, tile)."""
        world = {}

        closed = () if self.flag(0x2A6) else ('SaffronCity',)  # FLAG_GOT_TEA: the first guard drinks it, then all let you by

        def area(ids):
            if ids not in world:
                world[ids] = self.load_map(ids)
            return world[ids]

        def look(m, x, y):
            if 0 <= x < m['w'] and 0 <= y < m['h']:
                block = m['rows'][y][x]
                if block & 0x3FF != 0x3FF:
                    return block >> 10 & 3, block >> 12, m['attrs'][block & 0x3FF] & 0x1FF, m['attrs'][block & 0x3FF]

        def exit_of(m, spot):
            group, num, warp = m['warps'][spot]
            if not (0 < group < len(self.maps) and num < len(self.maps[group])):
                return None  # link rooms and dynamic warps
            there = area((group, num))
            if warp >= len(there['warp_list']):
                return None
            x, y = there['warp_list'][warp][:2]
            tile = look(there, x, y)
            if not tile:
                return None
            return (group, num), x, y + (tile[2] in DOORS), tile[1]

        x, y, _, elev = self.player()
        start = (self.map_id(), x, y, elev)
        came, queue = {start: None}, collections.deque([start])
        while queue:
            node = queue.popleft()
            ids, x, y, elev = node
            m = area(ids)
            here = look(m, x, y)
            if here and goal(ids, x, y, here):
                path = []
                while came[node]:
                    node, d, after = came[node]
                    path.append((d, after))
                return path[::-1]
            for d, (_, dx, dy, _) in DIRS.items():
                if here and d in WALLS.get(here[2], ''):
                    continue
                if here and EXITS.get(here[2]) == d and (x, y) in m['warps']:
                    new = exit_of(m, (x, y))
                    if new and self.map_name(new[0]) in closed and self.map_name(self.map_id()) not in closed:
                        continue  # the gate guards are thirsty
                    if new and new not in came and (ids, x, y) not in avoid:
                        came[new] = (node, d, new)
                        queue.append(new)
                    continue
                n, at, nx, ny = m, ids, x + dx, y + dy
                if not (0 <= nx < m['w'] and 0 <= ny < m['h']):
                    link = None
                    for side, offset, group, num in m['links']:
                        if side != 'DULR'.index(d) + 1:
                            continue
                        n = area((group, num))
                        tx = nx - offset if dy else (n['w'] - 1 if dx < 0 else 0)
                        ty = ny - offset if dx else (n['h'] - 1 if dy < 0 else 0)
                        if 0 <= tx < n['w'] and 0 <= ty < n['h']:
                            link = (group, num), tx, ty
                            break
                    if not link:
                        continue
                    at, nx, ny = link
                    n = area(at)
                there = look(n, nx, ny)
                if not there or OPPOSITE[d] in WALLS.get(there[2], ''):
                    continue
                if (nx, ny) in n['warps'] and there[2] in WARPS and there[2] not in EXITS:
                    if there[2] == 0x69 and d != 'U':
                        continue
                    new = exit_of(n, (nx, ny))
                    if new and self.map_name(new[0]) in closed and self.map_name(self.map_id()) not in closed:
                        continue  # the gate guards are thirsty
                    if new and new not in came and (at, nx, ny) not in avoid:
                        came[new] = (node, d, new)
                        queue.append(new)
                    continue
                if LEDGES.get(there[2]) == d:
                    nx, ny = nx + dx, ny + dy
                    there = look(n, nx, ny)
                    if not there or there[0]:
                        continue
                elif there[0] or (elev and there[1] not in (0, 15, elev)):
                    continue
                if (nx, ny) in n['blocked'] or (at, nx, ny) in avoid:
                    continue
                if there[2] in SPINS:  # slide until a stop tile or a wall
                    sd, seen = SPINS[there[2]], set()
                    while there[2] != STOP_SPIN and (nx, ny, sd) not in seen:
                        seen.add((nx, ny, sd))
                        sd = SPINS.get(there[2], sd)
                        tx, ty = nx + DIRS[sd][1], ny + DIRS[sd][2]
                        ahead = look(n, tx, ty)
                        if not ahead or ahead[0] or (tx, ty) in n['blocked'] or OPPOSITE[sd] in WALLS.get(ahead[2], ''):
                            break
                        nx, ny, there = tx, ty, ahead
                new = (at, nx, ny, elev if there[1] == 15 else there[1])
                if new not in came:
                    came[new] = (node, d, new)
                    queue.append(new)

    def interrupted(self):
        """Deal with whatever stopped a walk. True if the walk can go on."""
        for _ in range(150):  # battle transitions leave the overworld first
            if self.in_battle() or self.free() or (self.in_overworld() and self.locked()):
                break
            self.run(4)
        self.fought = False  # as opposed to a script that only talked
        for _ in range(8):
            if self.in_battle():
                self.run(60)
                result = self.fight(quiet=True)
                if result not in ('won', 'ran', 'caught'):
                    return False
                self.fought = True
            if self.free():
                return True
            status = self.talk(200)
            if status == 'choice' or status == 'busy':
                return False
            for _ in range(150):
                if self.in_battle() or self.free():
                    break
                self.run(4)
        return False

    def spot_items(self):
        """Mention item balls as they come on screen, once per call."""
        px, py = self.player()[:2]
        for _, raw, x, y in self.objects():
            key = self.map_id(), raw[8]
            if self.gfx.get(raw[5]) == 'ITEM_BALL' and not raw[2] & 1 and (raw[10], raw[9]) == key[0] \
                    and self.map_name(key[0]) != 'PalletTown_ProfessorOaksLab' and abs(x - px) <= 7 and abs(y - py) <= 5 and key not in self.spotted:
                self.spotted.add(key)
                self.items_seen[key] = x, y
                print(f'  in view: item ball, object {raw[8]} at {x},{y}')

    def follow(self, goal, what, careful=False):
        """Walk to a goal across maps, fighting on the way. True on arrival."""
        avoid, stuck, blocked_at, scripts = set(), 0, None, set()
        visits = collections.Counter()
        if self.free() and not self.resting and self.config['bench'] and self.party()[0]['name'] in self.config['bench']:
            self.tend()
        path = self.plan(goal)
        careful = careful and self.fitness() >= 0.35
        for _ in range(5000):
            if path is None:
                print(f'no walkable route to {what} from {self.map_name(self.map_id())} {self.player()[:2]}',
                      f'(blocked near {blocked_at})' if blocked_at else '(it may need an HM, an item or story progress)')
                return False
            if not path:
                return True
            d, after = path.pop(0)
            if self.cut_ahead(d) and not self.cut(d):
                return False
            src = self.map_id(), *self.player()[:2]
            why = self.step(d)
            self.spot_items()
            if why == 'blocked':
                stuck += 1
                self.run(16)
                if stuck >= 4:  # not an NPC passing by
                    blocked_at = self.map_name(after[0]), after[1], after[2]
                    avoid.add(after[:3])
                    stuck = 0
            elif why and why.startswith('entered'):
                print(' ', why)
                visits[self.map_id()] += 1
                if visits[self.map_id()] > 3:  # bouncing between floors: doors that the script keeps locked
                    avoid.update({src, (src[0], src[1] + DIRS[d][1], src[2] + DIRS[d][2])})
                    visits.clear()
                if self.get('B', 'gMapHeader', 0x15) == 1 and not self.flag(self.sys_flags + 6) and any(148 in self.mon(i)['moves'] for i in range(len(self.party()))):
                    self.flash()
            elif why and (not self.interrupted() or not self.fought and (self.map_id(), *self.player()[:2]) in scripts):
                # The same script twice in one place means that it is turning us back.
                print(f'stopped in {self.map_name(self.map_id())} at {self.player()[:2]}')
                return False
            else:
                stuck = 0
                if why and not self.fought:
                    scripts.add((self.map_id(), *self.player()[:2]))
                if why and self.free() and not self.resting and not self.tend(urgent=not careful) and careful:
                    print(f"  your decision: the party is worn out; `heal`, or `travel` again to press on")
                    print(f'stopped in {self.map_name(self.map_id())} at {self.player()[:2]}')
                    return False
            if (self.map_id(), *self.player()[:2]) != after[:3] or why:
                path = self.plan(goal, avoid)
        print('gave up: walked too far')
        return False

    def find_map(self, name):
        names = {n.lower(): (g, i) for g, group in enumerate(self.maps) for i, n in enumerate(group)}
        key = name.lower().replace('_', '')
        flat = {n.replace('_', ''): ids for n, ids in names.items()}
        if key in flat:
            return flat[key]
        near = [self.map_name(i) for n, i in flat.items() if key in n]
        die(f'no map "{name}"' + (f'; did you mean {", ".join(near[:12])}?' if near else ''))

    # --- gyms ---
    def leader(self, ids):
        """A gym's leader: trainer number, whether beaten, and party levels. None on other maps."""
        if not self.map_name(ids).endswith('_Gym'):
            return None
        events = self.get('I', self.get('I', self.get('I', 'gMapGroups', ids[0] * 4), ids[1] * 4), 4)
        for i in range(self.get('B', events)):
            script = self.get('I', self.get('I', events, 4), i * 24 + 16)
            code = self.mem(script, 64) if script else b''
            for at in range(len(code) - 4):  # look for its trainerbattle command
                n = struct.unpack_from('<H', code, at + 2)[0]
                if code[at] == 0x5C and code[at + 1] < 10 and 0 < n < 0x300:
                    kind, trainer = self.get('BB', 'gTrainers', n * 40)
                    if trainer == self.leader_class:
                        size, party = self.get('BxxxI', 'gTrainers', n * 40 + 32)
                        step = 16 if kind & 1 else 8  # custom moves make the entries longer
                        return n, bool(self.flag(0x500 + n)), [self.get('B', party, k * step + 2) for k in range(size)]

    def sealed(self):
        """Whether we are in a gym with an unbeaten leader. The rule is to stay until winning or whiting out."""
        found = self.leader(self.map_id())
        return bool(found and not found[1])

    def grind_limit(self):
        """(highest level to grind to, why); the level is None if no gym was chosen."""
        name = self.config.get('gym')
        if not name:
            return None, 'choose the gym you are preparing for first: `gym MAP` (or `gym none` for no limit)'
        if name == 'none':
            return 100, 'no gym'
        n, _, levels = self.leader(self.find_map(name))
        mean, top = sum(levels) / len(levels), max(levels) - self.hard_mode()  # Hard Mode's level cap is one lower
        if n in self.config.get('lost to', []):
            return top, f'{name}: after a defeat, up to L{top}'
        return min(top, round(mean) + 1), f'{name}: average {mean:.1f}, up to L{top} only after a defeat'

    def aim(self, name):
        if name != 'none':
            ids = self.find_map(name)
            if not self.leader(ids):
                return print('no gym leader on that map')
            name = self.map_name(ids)
        self.config['gym'] = name
        self.keep_config()
        limit, why = self.grind_limit()
        print(f'grind limit L{limit} ({why}); party:', ', '.join(f"{m['name']} L{m['level']}" for m in self.party()))

    def keep_config(self):
        with open(os.path.join(OUT, self.session + '.json'), 'w') as f:
            json.dump(self.config, f)

    def restore(self):
        """Heal from the bag, outside battle, without wasting much. The battle ration does not apply."""
        used = collections.Counter()
        stock = lambda: dict(self.pockets()[1]['items'])
        for i in range(len(self.party())):
            if not self.party()[i]['hp']:
                revive = next((n for n in ('REVIVE', 'MAX REVIVE') if n in stock()), None)
                if revive and self.do_item(revive, self.key_of(i)):
                    used[revive] += 1
            for _ in range(10):
                m, have = self.party()[i], [v for n, v in POTIONS.items() if n in stock()]
                gap = m['top'] - m['hp']
                if not m['hp'] or not have or not (gap >= min(have) or m['hp'] <= m['top'] / 2):
                    break
                before = stock()
                if not self.use_best_potion(i):
                    break
                used.update(n for n in POTIONS if before.get(n, 0) > stock().get(n, 0))
        self.tend()
        if used:
            self.note('healed from the bag: ' + ', '.join(f'{n} x{k}' for n, k in used.items()) + f'; party at {self.fitness():.0%}')
        return self.party_alive()

    def travel(self, name, spot=None):
        ids = self.find_map(name)
        if self.sealed() and ids != self.map_id():
            return print('not allowed: beat the gym leader or white out before leaving')
        if self.follow(lambda at, x, y, _: at == ids and (not spot or (x, y) == spot), name, careful=True):
            print('arrived:', self.map_name(ids), self.player()[:2])
            return True

    def heal(self):
        if self.sealed():
            self.restore()
            return print(f'in a gym, so healed from the bag only; party at {self.fitness():.0%}')
        centers = {(g, i) for g, group in enumerate(self.maps) for i, n in enumerate(group) if n.endswith('PokemonCenter_1F')}
        if not self.follow(lambda at, *_: at in centers, 'a Pokemon Center'):
            return False
        nurse = next(((x, y) for _, raw, x, y in self.objects() if self.gfx.get(raw[5]) == 'NURSE'), None)
        if not nurse:
            # Not close enough to be loaded yet, so read the map's own list.
            save = self.get('I', 'gSaveBlock1Ptr')
            nurse = next(self.get('hh', save + 0x8E0, i * 24 + 4) for i in range(16)
                         if self.gfx.get(self.get('B', save + 0x8E0, i * 24 + 1)) == 'NURSE')
        ids, counter = self.map_id(), (nurse[0], nurse[1] + 2)
        if not self.follow(lambda at, x, y, _: at == ids and (x, y) == counter, 'the nurse'):
            return False
        self.face('U')
        with contextlib.redirect_stdout(io.StringIO()) as said:
            asked = self.talk(200)
            ok = asked in ('choice', 'free')  # some builds heal without asking
            if asked == 'choice':
                self.tap('A')
            for _ in range(6 if asked == 'choice' else 0):
                ok = ok and self.talk(200) == 'free'
                if not self.locked():
                    break
        healed = all(m['hp'] == m['top'] for m in self.party())
        print('healed at' if ok and healed else 'healing went wrong at', self.map_name(ids))
        if not (ok and healed):
            print(said.getvalue())
        return ok and healed

    def grass(self):
        """Goal for the nearest tile of this map with land encounters."""
        home = self.map_id()
        return lambda ids, x, y, tile: ids == home and tile[0] == 0 and tile[3] >> 24 & 7 == 1

    def pace(self, at):
        """Walk to and fro in the grass until something interrupts. False if we cannot."""
        for _ in range(60):
            if not self.follow(at, 'tall grass'):
                return False
            x, y, _, elev = self.player()
            area, ways = self.load_map(self.map_id()), []
            for d, (_, dx, dy, _) in DIRS.items():
                nx, ny = x + dx, y + dy
                tile = self.tile(nx, ny)
                if 0 <= nx < area['w'] and 0 <= ny < area['h'] and tile and not tile[0] \
                        and tile[1] in (0, 15, elev) and tile[2] not in LEDGES and tile[2] not in WARPS \
                        and (nx, ny) not in area['blocked']:
                    ways.append((area['attrs'][area['rows'][ny][nx] & 0x3FF] >> 24 & 7 != 1, d))
            if not ways:
                break
            d = min(ways)[1]
            for _ in range(200):
                why = self.step(d)
                if why == 'blocked':
                    break
                if why:
                    return True
                d = OPPOSITE[d]
        print('could not find an encounter here')
        return False

    def hunt(self):
        if self.pace(self.grass()):
            for _ in range(100):
                if self.in_battle():
                    self.run(60)
                    return self.await_turn()
                self.run(8)
            print('something other than a battle started')

    def await_turn(self):
        """Advance battle text until we can choose an action."""
        for _ in range(60):
            if self.get('I', 'gBattlerControllerFuncs') & ~1 in self.copies['HandleInputChooseAction']:
                return self.brief()
            self.tap('B')
            self.run(20)

    def throw(self):
        """Throw the first ball in the bag, then play on to the next decision."""
        if not self.in_battle() or not self.cursor_to('gActionSelectionCursor', 1):
            return print('not at the battle menu')
        self.tap('A')
        self.run(120)
        if not self.callback('CB2_BagMenuRun'):
            return print('the bag did not open; take a screenshot')
        for _ in range(3):
            if self.get('H', 'gBagMenuState', 6) == 2:
                break
            self.tap('RIGHT')
            self.run(40)
        save = self.get('I', 'gSaveBlock1Ptr')
        if not self.get('H', save, 0x430):
            self.tap('B')
            self.run(120)
            return print('no balls left')
        self.tap('A')
        self.run(30)
        self.tap('A')
        self.run(120)
        return self.fight(turns=0)

    def key_of(self, slot):
        return self.mem('gPlayerParty', 8, slot * 100)  # personality and trainer ID

    def slot_of(self, who):
        """A party slot from its number (from 1) or a species name."""
        names = [m['name'] for m in self.party()]
        return names.index(who.upper()) if who.upper() in names else int(who) - 1

    def menu_slot(self, key):
        """Where a Pokemon is now: the battle party menu shows them in battle order."""
        return next(i for i in range(6) if self.key_of(i) == key)

    def foe_from(self, text, last):
        """The next opponent from "X is about to use Y": its types are known, its level assumed."""
        m = re.search(r'about to use (.+?)\.', text.replace('\n', ' '))
        if m and last:
            for species in range(1, 412):
                if self.text(self.mem('gSpeciesNames', 11, species * 11)) == m[1]:
                    return dict(name=m[1], level=last['level'], types=set(self.mem('gSpeciesInfo', 2, species * 28 + 6)))

    def folder(self, *parts):
        """A path in the current run's folder, or in the scratch folder if no run was started."""
        with contextlib.suppress(OSError):
            path = os.path.join(RUNS, open(os.path.join(OUT, 'run')).read().strip(), *parts)
            if self.session == 'main':
                os.makedirs(os.path.dirname(path), exist_ok=True)
                return path
        return os.path.join(OUT, self.session + '-' + parts[-1])

    def note(self, line):
        """Print a line and add it to the run's log."""
        print('  *', line)
        with open(self.folder('LOG.md'), 'a') as f:
            f.write(f"- [{self.clock()[10:]}, {self.map_name(self.map_id())}] {line}\n")

    def report_battle(self, result, record):
        """One row per battle, so that runs of different builds can be compared."""
        path = self.folder('battles.csv')
        fresh = not os.path.exists(path)
        now = self.party()
        faints = [m['name'] for m, (_, _, hp) in zip(now, record['start']) if hp and not m['hp']]
        clean = lambda v: '"' + str(v).replace('"', '') + '"'
        with open(path, 'a') as f:
            if fresh:
                f.write('play_time,map,opponent,foes,result,turns,potions,faints,party_before,party_after\n')
            f.write(','.join(map(clean, (self.clock()[10:], self.map_name(self.map_id()), record['who'], ' '.join(record['foes']),
                                         result, record['turns'], sum(record['potions'].values()), ' '.join(faints),
                                         ' '.join(f'{n}:{lv}' for n, lv, _ in record['start']),
                                         ' '.join(f"{m['name']}:{m['level']}:{m['hp']}/{m['top']}" for m in now)))) + '\n')
        if record['who'] != 'wild':
            self.note(f"{result} against {record['who']} ({', '.join(record['foes'])}) in {record['turns']} turns"
                      + (f"; fainted: {', '.join(faints)}" if faints else '') + (f"; {sum(record['potions'].values())} Potions" if record['potions'] else '')
                      + (f"; wanted more Potions than allowed for {', '.join(record['short'])}" if record['short'] else ''))
        elif result == 'lost' or faints:
            self.note(f"{result} against wild {', '.join(record['foes'])}; fainted: {', '.join(faints)}")

    def switch(self, slot):
        if not 0 <= slot < len(self.party()):
            return print('no such party member')
        key, menu = self.key_of(slot), lambda: self.callback('CB2_UpdatePartyMenu') and not self.fading()
        if self.in_battle() and 'about to use' in self.text(self.mem('gDisplayedStringBattle', 300)).replace('\n', ' ') and not menu():
            for _ in range(20):  # the offer to switch before the next opponent comes out
                self.tap('A')
                if self.until(menu, 40):
                    break
        if self.in_battle() and menu():
            if not self.send_next(key=key):
                return print('that one cannot come out')
        elif self.do_switch(key) and self.record:
            self.record['turns'] += 1
        self.fight(turns=0, answered=True)

    def do_switch(self, key):
        if not self.in_battle() or not self.cursor_to('gActionSelectionCursor', 2):
            return print('not at the battle menu')
        self.tap('A')
        if not self.until(lambda: self.task('Task_HandleChooseMonInput') is not None and not self.fading()):
            return print('the party menu did not open; take a screenshot')
        self.run(20)
        self.party_cursor(self.menu_slot(key))
        self.tap('A')
        self.until(lambda: self.task('Task_HandleSelectionMenuInput') is not None)
        self.run(20)
        self.tap('A')
        self.run(120)
        trapped = False
        if self.callback('CB2_UpdatePartyMenu'):
            trapped = True
            print('  cannot switch now')
            for _ in range(5):
                if not self.callback('CB2_UpdatePartyMenu'):
                    break
                self.tap('B')
                self.run(60)
        return not trapped

    def use_item(self, name, slot):
        """Use something from the ITEMS pocket on a party member."""
        used = self.do_item(name, self.key_of(slot))
        if used is None:
            return
        print(f'used {name}' if used else f'{name} had no effect')
        if self.in_battle():
            if self.record and used:
                self.record['turns'] += 1
            return self.fight(turns=0)
        m = self.party()[slot]
        print(f"  {m['name']} HP {m['hp']}/{m['top']} {m['status']}")

    def do_item(self, name, key):
        """True if the item was used up, False if it did nothing, None if we could not try."""
        fighting = self.in_battle()
        stock = lambda: next((n for item, n in self.pockets()[1]['items'] if item == name), 0)
        before, order = stock(), [item for item, _ in self.pockets()[1]['items']]
        if not before:
            return print(f'no "{name}"; have:', ', '.join(order))
        rationed = fighting and name in HEALERS
        if rationed and self.potion_refused(key):
            return print('not allowed:', self.potion_refused(key))
        if fighting and self.hard_mode():
            return print('not allowed: Hard Mode allows no items in battle')
        if fighting and self.task('Task_HandleChooseMonInput') is None and not self.cursor_to('gActionSelectionCursor', 1):
            return print('not at the battle menu')
        if not fighting and not (self.free() and self.start_menu(2)):
            return print('cannot open the bag now')
        self.tap('A')
        if not self.until(lambda: self.callback('CB2_BagMenuRun') and not self.fading()):
            return print('the bag did not open; take a screenshot')
        self.run(60)
        for _ in range(3):
            if self.get('H', 'gBagMenuState', 6) == 0:
                break
            self.tap('LEFT')
            self.run(40)
        row = lambda: self.get('H', 'gBagMenuState', 8) + self.get('H', 'gBagMenuState', 14)
        for _ in range(50):
            if row() == order.index(name):
                break
            self.tap('DOWN' if row() < order.index(name) else 'UP')
            self.run(4)
        self.tap('A')
        self.run(40)
        self.tap('A')
        if not self.until(lambda: self.task('Task_HandleChooseMonInput') is not None and not self.fading()):
            if self.in_battle():
                return print('that item is not used on a Pokemon; take a screenshot')
            # A field item (Repel, Escape Rope): confirm USE and let it work.
            for _ in range(3):
                self.tap('A')
                self.run(60)
            for _ in range(10):
                if self.free():
                    break
                self.tap('B')
                self.run(60)
            return print(f'used {name} in the field')
        self.run(20)
        self.party_cursor(self.menu_slot(key))
        self.tap('A')
        for n in range(30):
            self.run(40)
            if stock() < before:
                break
            if not fighting and n > 3:
                self.tap('B')  # in the field, a message waits for a button before the item is spent
        used = stock() < before
        if used and rationed and self.record:
            self.record['potions'][key.hex()] = self.record['potions'].get(key.hex(), 0) + 1
        self.run(120)
        if fighting:
            for _ in range(10):  # an item without effect leaves us in the menus
                if not self.callback('CB2_UpdatePartyMenu') and not self.callback('CB2_BagMenuRun'):
                    break
                self.tap('B')
                self.run(60)
        else:
            self.back_out()
        return used

    def learn(self, slot):
        """Accept a new move, forgetting move 0-3, or decline it (None), and play on."""
        if not self.learning():
            return print('no move is on offer')
        if slot is None or self.pick_forgotten(slot):
            if self.in_battle():
                self.fight(answered=True)
            else:
                self.dismiss(answered=True)

    def pick_forgotten(self, slot):
        for _ in range(25):
            if self.callback('CB2_RunPokemonSummaryScreen') and not self.fading():
                break
            self.tap('A')
            self.run(40)
        else:
            return print('the move list did not open; take a screenshot')
        self.run(60)
        for _ in range(slot):
            self.tap('DOWN')
            self.run(10)
        self.tap('A')
        self.run(90)
        return True

    def type_name(self, name):
        """Replace whatever the naming screen holds with NAME, and confirm."""
        for _ in range(60):
            if self.callback('CB2_NamingScreen') and not self.fading():
                break
            self.run(8)
        else:
            return print('the naming screen is not open')
        self.run(60)
        screen = self.get('I', 'sNamingScreen')
        keys = [[self.mem('sKeyboardChars', 8, page * 32 + row * 8) for row in range(4)] for page in range(3)]
        codes = {c: code for code, c in reversed(list(self.chars.items()))}
        typed = lambda: self.text(self.mem(screen, 16, 0x1800))
        for _ in range(12):
            if not typed():
                break
            self.tap('B')
        for i, want in enumerate(name):
            spots = [(page, x, y) for page in range(3) for y in range(4) for x in range(8)
                     if keys[page][y][x] == codes.get(want) and (want != ' ' or page < 2 and x == 6)]
            if not spots:
                return print(f'cannot type "{want}"')
            page = lambda: self.get('B', 'sPageToKeyboardId', self.get('B', screen, 0x1E22))
            for _ in range(3):
                if page() in [s[0] for s in spots]:
                    break
                self.tap('SELECT')
                self.run(60)
            _, x, y = next(s for s in spots if s[0] == page())
            cursor = lambda: self.get('hh', 'gSprites', self.get('B', screen, 0x1E23) * 0x44 + 0x2E)
            for _ in range(20):
                cx, cy = cursor()
                if (cx, cy) == (x, y):
                    break
                self.tap(('RIGHT' if cx < x else 'LEFT') if cx != x else 'DOWN' if cy < y else 'UP')
            self.tap('A')
            self.run(8)
            if typed() != name[:i + 1]:
                return print(f'typed "{typed()}" instead of "{name[:i + 1]}"; take a screenshot')
        self.tap('START')
        self.run(20)
        self.tap('A')
        self.run(150)
        for _ in range(8):  # with a full party, a note says which box it went to
            if not self.callback('CB2_NamingScreen'):
                break
            self.tap('A')
            self.run(100)
        print('named', name)

    def intro(self, name, rival, *options):
        """From power-on to the bedroom. Every default answer is the one we want, except for the options."""
        options = [o.upper() for o in options]
        names, girl, hard = [name, rival], 'GIRL' in options, 'HARD' in options
        for _ in range(600):
            if self.free():
                return print('in the bedroom')
            if self.callback('CB2_NamingScreen'):
                if not names:
                    return print('the intro asked for a name again; take a screenshot')
                self.type_name(names.pop(0))
            if girl and any(self.get('IB', 'gTasks', i * 40) == (self.sym['Task_OakSpeech_HandleGenderInput'] | 1, 1) for i in range(16)):
                self.run(20)
                self.tap('DOWN')
                girl = False
            if hard and self.in_overworld() and self.choosing() == 'Task_MultichoiceMenu_HandleInput':
                self.run(20)
                self.tap('DOWN')
                hard = False
            self.tap('A')
            self.run(30)
        print('the intro did not finish; take a screenshot')

    def nickname(self, name):
        for _ in range(8):
            if self.callback('CB2_NamingScreen'):
                break
            self.tap('A')
            self.run(60)
        self.type_name(name)
        if self.in_battle():
            self.fight()

    def start_menu(self, entry):
        """Open the Start menu with the cursor on an entry (1 POKeMON, 2 BAG, 4 SAVE)."""
        for attempt in range(2):  # a press right after a walk or a closed box can be ignored
            self.tap('START')
            self.run(40)
            for _ in range(10):
                if self.get('B', 'sStartMenuOrder', self.get('B', 'sStartMenuCursorPos')) == entry:
                    return True
                self.tap('DOWN')
                self.run(8)
            self.tap('B')
            self.run(40)
        print('that entry is not in the Start menu; take a screenshot')

    def party_cursor(self, slot, field=9):
        for _ in range(12):
            if self.get('b', 'gPartyMenu', field) == slot:
                return True
            self.tap('DOWN' if self.get('b', 'gPartyMenu', field) < slot else 'UP')
            self.run(8)

    def back_out(self):
        for _ in range(20):
            if self.free():
                return True
            self.tap('B')
            self.run(40)

    def make_lead(self, slot, quiet=False, retry=True):
        if not 0 < slot < len(self.party()):
            return print('pick a party member from 2 up')
        if not self.free() or not self.start_menu(1):
            return print('cannot open the party menu now')
        self.tap('A')
        self.until(lambda: self.task('Task_HandleChooseMonInput') is not None and not self.fading())
        self.run(20)
        self.party_cursor(slot)
        self.tap('A')
        self.until(lambda: self.task('Task_HandleSelectionMenuInput') is not None)
        self.run(20)
        menu = self.get('I', 'sPartyMenuInternal')
        actions = list(self.mem(menu, self.get('B', menu, 0x17), 0xF))
        if 1 not in actions:  # a press was lost on the way in: start again
            self.back_out()
            return self.make_lead(slot, quiet, False) if retry else print('could not reach SWITCH; take a screenshot')
        for _ in range(actions.index(1)):  # SWITCH comes after any field moves
            self.tap('DOWN')
        self.tap('A')
        self.run(30)
        self.party_cursor(0, 10)
        self.tap('A')
        self.run(90)
        self.back_out()
        if not quiet:
            print('party:', ', '.join(f"{m['name']} L{m['level']} {m['hp']}/{m['top']}" for m in self.party()))

    def save_game(self, path=None):
        if not self.free():
            return print('cannot save now: no control')
        if not self.start_menu(4):
            return
        saved = False
        for _ in range(40):
            self.tap('A')
            self.run(40)
            saved |= 'saved the game' in self.text(self.mem('gStringVar4', 200)).replace('\n', ' ')
            if self.free():
                break
        if not saved or not self.free():
            return print('saving went wrong; take a screenshot')
        print('saved in-game at', self.map_name(self.map_id()), self.player()[:2], self.clock())
        if path:
            path = path if '/' in path else self.folder('saves', path.removesuffix('.sav') + '.sav')
            if not self.lib.pt_write_sav(self.core, path.encode()):
                die('could not write ' + path)
            print('exported', os.path.relpath(path, ROOT))

    def task(self, name):
        """Index of an active task, or None."""
        return next((i for i in range(16) for f, on in [self.get('IB', 'gTasks', i * 40)]
                     if on and f & ~1 in self.copies[name]), None)

    def until(self, ready, frames=400):
        for _ in range(frames // 4):
            if ready():
                return True
            self.run(4)
        return False

    def item(self, number):
        return self.text(self.mem('gItems', 14, number * 44))

    def pockets(self):
        save, key = self.get('I', 'gSaveBlock1Ptr'), self.get('I', self.get('I', 'gSaveBlock2Ptr'), 0xF20)
        out = {}
        for name, offset, size in (('items', 0x310, 42), ('key', 0x3B8, 30), ('balls', 0x430, 13), ('tms', 0x464, 58), ('berries', 0x54C, 43)):
            slots = [self.get('HH', save, offset + i * 4) for i in range(size)]
            out[name] = [(self.item(i), n ^ key & 0xFFFF) for i, n in slots if i]
        return self.get('I', save, 0x290) ^ key, out

    def show_bag(self):
        money, pockets = self.pockets()
        print(f'money {money};', '; '.join(f'{p}: ' + ', '.join(f'{n} x{c}' for n, c in slots) for p, slots in pockets.items() if slots))

    def shop(self, wanted=()):
        """Talk to this Mart's clerk; list the stock, or buy [(item name, count)]."""
        if self.task('Task_ShopMenu') is None:
            clerk = next((raw[8] for _, raw, _, _ in self.objects() if self.gfx.get(raw[5]) == 'CLERK'), None)
            if clerk is None:
                return print('no clerk here')
            with contextlib.redirect_stdout(io.StringIO()):
                self.talkto(clerk)
        if self.task('Task_ShopMenu') is None:
            return print('the shop menu did not open; take a screenshot')
        self.run(20)
        base, count = self.get('I', 'sShopData', 4), self.get('H', 'sShopData', 0x10)
        stock = [self.get('H', base, i * 2) for i in range(count)]
        names = [self.item(i) for i in stock]
        if not wanted:
            print('sells:', ', '.join(f"{n} {self.get('H', 'gItems', i * 44 + 16)}" for n, i in zip(names, stock)))
        else:
            self.tap('A')
        for name, amount in wanted:
            if name not in names:
                print(f'"{name}" is not sold here:', ', '.join(names))
                continue
            if not self.until(lambda: self.task('Task_BuyMenu') is not None and not self.fading()):
                return print('the buy list did not open; take a screenshot')
            self.run(30)
            row = lambda: sum(self.get('HH', 'sShopData', 0xC))
            for _ in range(60):
                if row() == names.index(name):
                    break
                self.tap('DOWN' if row() < names.index(name) else 'UP')
            how_many, price = 'Task_BuyHowManyDialogueHandleInput', self.get('H', 'gItems', stock[names.index(name)] * 44 + 16)
            for _ in range(4 if self.pockets()[0] >= price else 0):  # the list may ignore the first press
                if self.task('Task_BuyMenu') is not None:
                    self.tap('A')
                if self.until(lambda: self.task(how_many) is not None, 200):
                    break
            else:
                print('cannot buy', name, '(not enough money?)')
                self.tap('A')
                self.run(60)
                continue
            data = self.task(how_many) * 40 + 8
            for _ in range(99):
                have = self.get('h', 'gTasks', data + 2)
                if have >= amount or have == self.get('H', 'sShopData', 0x14):
                    break
                self.tap('UP')
            print(f"bought {self.get('h', 'gTasks', data + 2)} {name}")
            for _ in range(20):  # confirm, then dismiss the thanks
                if self.task('Task_BuyMenu') is not None:
                    break
                self.tap('A')
                self.run(40)
        self.back_out()
        self.show_bag()

    def seconds(self):
        save = self.get('I', 'gSaveBlock2Ptr')
        hours, minutes, seconds = self.get('HBB', save, 0xE)
        return hours * 3600 + minutes * 60 + seconds

    def clock(self):
        return 'play time %d:%02d:%02d' % self.get('HBB', self.get('I', 'gSaveBlock2Ptr'), 0xE)

    def catch(self, species, nickname=None, least=0):
        """Hunt for a species in this map's grass; other wild Pokemon are fought or fled."""
        species = species.upper()
        for _ in range(150):
            if not self.tend():
                home = self.map_name(self.map_id())
                if not self.heal() or not self.travel(home):
                    return print('catch stopped')
            if not self.pace(self.grass()):
                return
            if not self.await_battle():
                if not self.interrupted():
                    return print('catch stopped')
                continue
            self.run(60)
            with contextlib.redirect_stdout(io.StringIO()):
                self.await_turn()
            foe = self.battler(1)
            if foe['name'] != species or foe['level'] < least:
                if self.fight(quiet=True) not in ('won', 'ran', 'caught'):
                    return print('catch stopped')
                continue
            print(f'  found {species} L{foe["level"]}')
            self.record = record = dict(who='wild', foes=[f'{species} L{foe["level"]}'], turns=0, potions={}, short=[],
                          start=[(m['name'], m['level'], m['hp']) for m in self.party()])
            for _ in range(30):
                record['turns'] += 1
                if not self.in_battle():
                    break
                me, foe = self.battler(0), self.battler(1)
                balls = sum(n for _, n in self.pockets()[1]['balls'])
                if not balls:
                    return print('no balls left')
                hits = []
                for slot, move in enumerate(me['moves']):
                    if move and me['pp'][slot] and self.get('B', 'gBattleMoves', move * 12 + 1):
                        only = dict(me, moves=tuple(move if i == slot else 0 for i in range(4)))
                        hits.append((-self.odds(only, foe, foe['hp'] / foe['top'])[1], slot))
                gentle = [h for h in hits if -h[0] >= 4]  # frail species take twice the estimate
                with contextlib.redirect_stdout(io.StringIO()):
                    if me['hp'] and foe['hp'] > foe['top'] * 0.4 and gentle:
                        ended = self.fight(max(gentle)[1], 1)
                    else:
                        ended = self.throw()
                if self.asks(self.text(self.mem('gDisplayedStringBattle', 300))) and 'nickname' in self.text(self.mem('gDisplayedStringBattle', 300)):
                    self.report_battle('caught', record)
                    record['reported'] = True
                    self.note(f'caught {species} L{foe["level"]}' + (f' "{nickname}"' if nickname else ''))
                    if nickname:
                        return self.nickname(nickname)
                    return self.fight()
                if ended == 'lost':
                    return print('catch stopped: lost')
            print('  it got away')
            self.settle()

    # --- looking after the party ---
    def fitness(self):
        """Share of the fighting party's HP that is left."""
        mons = [m for m in self.party() if m['name'] not in self.config['bench']] or self.party()
        return sum(m['hp'] for m in mons) / max(1, sum(m['top'] for m in mons))

    def use_best_potion(self, i):
        m, stock = self.party()[i], dict(self.pockets()[1]['items'])
        have = sorted((v, n) for n, v in POTIONS.items() if n in stock)
        if have:
            pick = next((n for v, n in have if v >= m['top'] - m['hp']), have[-1][1])
            if self.do_item(pick, self.key_of(i)):
                print(f"  used {pick} on {m['name']} ({m['hp']}/{m['top']})")
                return True

    def tend(self, urgent=False):
        """Cure poison and pick a fit leader. False if the party needs a Pokemon Center."""
        for i, m in enumerate(self.party()):
            cure = {'paralyzed': 'PARLYZ HEAL', 'burned': 'BURN HEAL', 'asleep': 'AWAKENING', 'frozen': 'ICE HEAL'}.get(m['status'])
            if cure and m['hp'] and cure in dict(self.pockets()[1]['items']):
                self.do_item(cure, self.key_of(i))
                print(f"  used {cure} on {m['name']}")
            if m['hp'] and m['status'] == 'poisoned':
                if any(n == 'ANTIDOTE' for n, _ in self.pockets()[1]['items']):
                    self.do_item('ANTIDOTE', self.key_of(i))
                    print(f"  used ANTIDOTE on {m['name']}")
                elif m['hp'] < 12 and urgent:
                    self.use_best_potion(i)
        mons = self.party()
        fit = [i for i, m in enumerate(mons) if m['hp'] > m['top'] * 0.5 and m['name'] not in self.config['bench'] and self.fuel(i)]
        if not fit:
            fit = [i for i, m in enumerate(mons) if m['hp'] > m['top'] * LOW_HP and m['name'] not in self.config['bench'] and self.fuel(i)]
        if not fit:
            best = max(range(len(mons)), key=lambda i: mons[i]['hp'] and mons[i]['level'])
            if not urgent or not self.use_best_potion(best):
                if best and mons[0]['hp'] <= mons[0]['top'] * LOW_HP and mons[best]['hp'] > mons[0]['hp']:
                    self.make_lead(best, quiet=True)
                return False
            fit = [best]
        # The weakest fit member leads: it shares the experience, and the autopilot swaps it out of danger.
        want = min(fit, key=lambda i: mons[i]['level'])
        if 0 not in fit or mons[0]['level'] >= mons[want]['level'] + 2:
            if want:
                self.make_lead(want, quiet=True)
        return self.fitness() >= 0.35

    def fuel(self, i):
        """PP left in a member's attacks, or 0 if nearly spent."""
        m = self.mon(i)
        left = sum(m['pp'][n] for n, move in enumerate(m['moves']) if move and self.get('B', 'gBattleMoves', move * 12 + 1))
        return left if left > 4 else 0

    # --- trainers ---
    def flag(self, number):
        return self.get('B', self.get('I', 'gSaveBlock1Ptr'), 0xEE0 + number // 8) >> number % 8 & 1

    def trainers(self, ids):
        """{object ID: (x, y)} of the trainers on a map that are not beaten yet."""
        out, events = {}, self.get('I', self.get('I', self.get('I', 'gMapGroups', ids[0] * 4), ids[1] * 4), 4)
        for i in range(self.get('B', events)):
            raw = self.mem(self.get('I', events, 4), 24, i * 24)
            x, y, _, _, kind = struct.unpack_from('<hhBBxxH', raw, 4)
            script, hidden = struct.unpack_from('<IH', raw, 16)
            code = self.mem(script, 4) if script else b'\0'
            if raw[2] != 0xFF and kind and code[0] == 0x5C and not (hidden and self.flag(hidden)):
                if not self.flag(0x500 + struct.unpack_from('<H', code, 2)[0]):
                    out[raw[0]] = x, y
        return out

    def clear(self, names):
        """Beat every reachable trainer on some maps, collecting the items we walk past."""
        areas, tried = [self.find_map(n) for n in names], collections.Counter()
        self.lost = False
        for _ in range(200):
            if not self.free():
                self.settle(200)
                if not self.free() and not self.interrupted():
                    return print('clear stopped: something needs a decision')
            if self.lost:
                return print('clear stopped: the battle was lost')
            sealed = self.sealed()
            if sealed:
                self.restore()  # no way out, so fight on with whatever is left
            elif not self.tend():
                print(f'  fitness {self.fitness():.0%}: going to heal')
                if not self.heal():
                    return print('clear stopped on the way to heal')
                self.tend()
            targets = {}
            for ids in [a for a in areas if not sealed or a == self.map_id()]:
                live = {raw[8]: (x, y) for _, raw, x, y in self.objects() if (raw[10], raw[9]) == ids}
                for n, spot in self.trainers(ids).items():
                    if tried[ids, n] < 3:
                        targets[ids, *(live.get(n, spot) if ids == self.map_id() else spot)] = ids, n
            for (ids, n), spot in list(self.items_seen.items()):
                if ids in areas and tried[ids, n] < 2 and (not sealed or ids == self.map_id()):
                    targets[ids, *spot] = ids, n
            near = {(ids, x + dx, y + dy): (ids, n) for (ids, x, y), (_, n) in targets.items() for _, dx, dy, _ in DIRS.values()}
            goal = lambda ids, x, y, _: (ids, x, y) in near
            if not targets or self.plan(goal) is None:
                break
            before = self.map_id()
            if not self.follow(goal, 'a trainer', careful=True):
                if not self.party_alive() or self.in_battle() or not self.free():
                    return print('clear stopped')
                tried['stops'] += 1
                if tried['stops'] > 25:
                    return print('clear stopped: interrupted too often')
                continue
            ids, n = near.get((self.map_id(), *self.player()[:2]), (None, None))
            if ids is None:
                continue
            tried[ids, n] += 1
            item = (ids, n) in self.items_seen
            if not item and n not in self.trainers(ids):
                continue
            with contextlib.redirect_stdout(io.StringIO()) as said:
                self.talkto(n)
            if item:
                self.items_seen.pop((ids, n), None)
                got = re.search(r'(?:found|Obtained)[^!]*!?', said.getvalue().replace('\n  | ', ' '))
                print('  item:', got[0] if got else 'nothing')
            if self.await_battle() or not self.free():
                if not self.interrupted():
                    return print('clear stopped')
        left = {self.map_name(ids): list(self.trainers(ids)) for ids in areas if self.trainers(ids)}
        print('cleared', ' '.join(names), f'- cannot reach or beat yet: {left}' if left else '- every trainer beaten')
        self.info()

    def party_alive(self):
        return any(m['hp'] for m in self.party())

    def train(self, level, slots):
        """Bring party members up to a level one after another."""
        keys = [self.key_of(i) for i in (slots or range(len(self.party())))]
        for key in keys:
            m = self.mon(self.menu_slot(key))
            if m['level'] < level:
                if self.menu_slot(key):
                    self.make_lead(self.menu_slot(key), quiet=True)
                self.grind(level, key)
                if self.mon(self.menu_slot(key))['level'] < level:
                    return

    def teach(self, item, slot, forget=None):
        """Use a TM or HM from the TM Case."""
        key = self.key_of(slot)
        order = [n for n, _ in self.pockets()[1]['tms']]
        if item not in order:
            return print(f'no {item}; have:', ', '.join(order))
        before = self.mon(slot)['moves']
        if all(before) and forget is None:
            return print('it knows four moves: say which slot to forget:', ', '.join(map(self.move_name, before)))
        if not self.free() or not self.start_menu(2):
            return print('cannot open the bag now')
        self.tap('A')
        self.until(lambda: self.callback('CB2_BagMenuRun') and not self.fading())
        self.run(60)
        for _ in range(3):
            pocket = self.get('H', 'gBagMenuState', 6)
            if pocket == 1:
                break
            self.tap('RIGHT' if pocket < 1 else 'LEFT')
            self.run(40)
        row = lambda: self.get('H', 'gBagMenuState', 10) + self.get('H', 'gBagMenuState', 16)
        want = [n for n, _ in self.pockets()[1]['key']].index('TM CASE')
        for _ in range(40):
            if row() == want:
                break
            self.tap('DOWN' if row() < want else 'UP')
            self.run(4)
        self.tap('A')
        self.run(40)
        self.tap('A')
        self.run(200)
        row = lambda: sum(self.get('HH', 'sTMCaseStaticResources', 8))
        want = [n for n, _ in self.pockets()[1]['tms']].index(item)
        for _ in range(60):
            if row() == want:
                break
            self.tap('DOWN' if row() < want else 'UP')
            self.run(4)
        self.tap('A')
        self.run(40)
        for _ in range(12):  # USE, then the "booted up" text and its question
            if self.task('Task_HandleChooseMonInput') is not None and not self.fading():
                break
            self.tap('A')
            self.run(60)
        else:
            return print('could not get to the party menu; take a screenshot')
        self.run(20)
        self.party_cursor(self.menu_slot(key))
        self.tap('A')
        self.run(60)
        if all(before):
            if not self.pick_forgotten(forget):
                self.back_out()
                return print('it cannot learn that')
        self.run(200)
        for _ in range(12):
            if self.free():
                break
            self.tap('B')
            self.run(60)
        self.back_out()
        after = self.mon(self.menu_slot(key))
        new = set(after['moves']) - set(before)
        if not new:
            return print(f"{after['name']} did not learn it")
        lost = set(before) - set(after['moves'])
        self.note(f"taught {after['name']} {self.move_name(new.pop())}" + (f' over {self.move_name(lost.pop())}' if lost else ''))

    def flash(self):
        slot = next((i for i in range(len(self.party())) if 148 in self.mon(i)['moves']), None)
        if slot is None or not self.free() or not self.start_menu(1):
            return print('cannot use Flash now')
        self.tap('A')
        self.until(lambda: self.task('Task_HandleChooseMonInput') is not None and not self.fading())
        self.run(20)
        self.party_cursor(slot)
        self.tap('A')
        self.until(lambda: self.task('Task_HandleSelectionMenuInput') is not None)
        self.run(20)
        menu = self.get('I', 'sPartyMenuInternal')
        actions = list(self.mem(menu, self.get('B', menu, 0x17), 0xF))
        for _ in range(actions.index(FLASH_ACTION)):
            self.tap('DOWN')
        self.tap('A')
        self.run(120)
        for _ in range(12):
            if self.free():
                break
            self.tap('B')
            self.run(60)
        print('used Flash' if self.flag(self.sys_flags + 6) else 'Flash did nothing here')

    def can_cut(self):
        return self.flag(self.sys_flags + 0x21) and any(CUT in self.mon(i)['moves'] for i in range(len(self.party())))

    def cut_ahead(self, d):
        x, y = self.player()[:2]
        spot = x + DIRS[d][1], y + DIRS[d][2]
        return any((ox, oy) == spot and self.gfx.get(raw[5]) == 'CUT_TREE' and not raw[2] & 1 for _, raw, ox, oy in self.objects())

    def cut(self, d):
        self.face(d)
        with contextlib.redirect_stdout(io.StringIO()):
            for _ in range(4):
                if self.talk(20) != 'choice':
                    break
                self.tap('A')
            self.settle(600)
        if self.cut_ahead(d):
            return print('the tree did not fall; take a screenshot')
        print('  cut down a tree')
        return True

    def open_storage(self, option):
        """Walk to this Pokemon Center's PC and open SOMEONE'S PC on a main-menu option (0 withdraw, 1 deposit)."""
        home, w, h = self.map_id(), *self.get('ii', 'VMap')
        pcs = [(x, y) for y in range(h - 14) for x in range(w - 14) if (self.tile(x, y) or (0, 0, 0))[2] == 0x83]
        if not pcs:
            return print('no PC on this map')
        below = {(x, y + 1) for x, y in pcs}
        if not self.follow(lambda ids, x, y, _: ids == home and (x, y) in below, 'the PC'):
            return False
        self.face('U')
        for _ in range(30):  # boot-up text, then "Which PC should be accessed?"
            if self.task('Task_PCMainMenu') is not None:
                break
            self.tap('A')
            self.run(40)
        else:
            return print('the storage menu did not open; take a screenshot')
        self.run(30)
        for _ in range(option):
            self.tap('DOWN')
            self.run(10)
        self.tap('A')
        return self.until(lambda: self.task('Task_PokeStorageMain') is not None and not self.fading(), 800) or \
            print('the boxes did not open; take a screenshot')

    def close_storage(self):
        for _ in range(40):
            if self.free():
                return True
            if self.choosing() == 'Task_YesNoMenu_HandleInput' or self.task('Task_PokeStorageMain') is None:
                self.tap('B')  # "Continue BOX operations?" or the menus outside: no, leave
            else:
                self.tap('B')
            self.run(60)
        print('could not leave the PC; take a screenshot')

    def deposit(self, slot):
        """Put party member `slot` (2-6) in the first box, for gyms whose official limits the party."""
        key = self.key_of(slot)
        if not self.open_storage(1):
            return
        self.run(30)
        before, slot = [m['name'] for m in self.party()], self.menu_slot(key)  # walking to the PC may change the order
        if not 1 <= slot < len(before):
            self.close_storage()
            return print('the first party member cannot be deposited; `lead` someone else')
        self.tap('RIGHT')  # party slots 2-6 are in the right-hand column
        self.run(15)
        for _ in range(slot - 1):
            self.tap('DOWN')
            self.run(15)
        self.tap('A')  # STORE
        self.run(40)
        self.tap('A')
        self.run(60)
        self.tap('A')  # in BOX1, or the box shown
        self.run(150)
        self.close_storage()
        after = [m['name'] for m in self.party()]
        print('deposited', before[slot], '; party:', ', '.join(after) if len(after) < len(before) else 'unchanged, take a screenshot')

    def withdraw(self, name):
        """Take a Pokemon back from the first box, by species name."""
        boxed = [self.box_name(i) for i in range(30)]
        if name.upper() not in boxed:
            return print('not in box 1:', ', '.join(n for n in boxed if n) or 'empty')
        index = boxed.index(name.upper())
        if not self.open_storage(0):
            return
        self.run(30)
        for _ in range(index // 6):
            self.tap('DOWN')
            self.run(15)
        for _ in range(index % 6):
            self.tap('RIGHT')
            self.run(15)
        self.tap('A')  # WITHDRAW
        self.run(40)
        self.tap('A')
        self.run(150)
        self.close_storage()
        print('party:', ', '.join(m['name'] for m in self.party()))

    def doors(self):
        """Silph Co.: open each Card Key door on this floor that can be reached and is still shut."""
        home = self.map_id()
        events = json.load(open(os.path.join(ROOT, 'data', 'maps', self.map_name(home), 'map.json')))['bg_events']
        groups = collections.defaultdict(list)
        for e in events:
            if 'EventScript_Door' in e.get('script', ''):
                groups[e['script']].append((e['x'], e['y']))
        for script, tiles in groups.items():
            if not any(self.tile(*t) and self.tile(*t)[0] for t in tiles):
                continue  # open already
            print(f'  door {script.split("_")[-1]} at {tiles[0]}')
            beside = {(x - dx, y - dy): d for x, y in tiles for d, (_, dx, dy, _) in DIRS.items() if (x - dx, y - dy) not in tiles}
            if self.follow(lambda ids, x, y, _: ids == home and (x, y) in beside, f'door {tiles[0]}'):
                self.face(beside[self.player()[:2]])
                self.talk(200)
        if not groups:
            print('no Card Key doors on this map')

    def trashcans(self):
        """Vermilion Gym: search cans until one hides a switch, then the cans next to it.

        Only the text on screen is used, as a player would.
        """
        events = self.get('I', 'gMapHeader', 4)
        signs = [self.get('HH', self.get('I', events, 16), i * 12) for i in range(self.get('B', events, 3))]
        block = lambda x, y: self.get('H', self.get('I', 'VMap', 8), 2 * (x + 7 + self.get('i', 'VMap') * (y + 7))) & 0x3FF
        kinds = collections.Counter(block(*c) for c in signs)
        cans = [c for c in signs if block(*c) == kinds.most_common(1)[0][0]]
        if len(cans) < 9:
            return print('no field of trash cans on this map')
        step = min(abs(a[0] - b[0]) + abs(a[1] - b[1]) for a in cans for b in cans if a != b)
        first, todo, tries = None, list(cans), 0
        while tries < 200:
            at, home = self.player()[:2], self.map_id()
            can = min(todo, key=lambda c: abs(c[0] - at[0]) + abs(c[1] - at[1]))
            beside = {(can[0] - dx, can[1] - dy): d for d, (_, dx, dy, _) in DIRS.items()}
            if not self.follow(lambda ids, x, y, _: ids == home and (x, y) in beside, f'the can at {can}'):
                return
            self.face(beside[self.player()[:2]])
            with contextlib.redirect_stdout(io.StringIO()) as said:
                self.talk(40)
            text, tries = said.getvalue().replace('\n  | ', ' '), tries + 1
            if 'second' in text:
                self.note(f'solved the trash cans after {tries} tries')
                return True
            if 'already' in text or 'reset' not in text and 'first' not in text and first:
                return print('unexpected text:', text)
            if 'first' in text:
                first = can
                todo = [c for c in cans if abs(c[0] - can[0]) + abs(c[1] - can[1]) == step]
            elif first:  # wrong second can: both switches have moved
                first, todo = None, list(cans)
            else:
                todo.remove(can)
        print('gave up on the trash cans')

    # --- keeping a record ---
    def snap(self, name):
        folder = os.path.dirname(self.folder('screenshots', 'x'))
        count = sum(f.endswith('.png') for f in os.listdir(folder)) if os.path.isdir(folder) else 0
        self.shot(self.folder('screenshots', f'{count + 1:02}-{name}.png'))

    def screen(self, entry, name):
        """Screenshot of a Start menu screen (1 POKeMON, 3 Trainer Card)."""
        if self.free() and self.start_menu(entry):
            self.tap('A')
            self.run(200)
            self.snap(name)
            self.back_out()

    def milestone(self, name):
        self.screen(1, name + '-party')
        self.screen(3, name + '-card')
        self.save_game(name)
        self.note(f'milestone {name}: ' + ', '.join(
            f"{m['name']} L{m['level']} ({'/'.join(self.move_name(v) for v in m['moves'] if v)})"
            for m in map(self.mon, range(len(self.party())))) + f'; money {self.pockets()[0]}')

    def grind(self, level, key=None):
        limit, why = self.grind_limit()
        if limit is None or level > limit:
            return print('not allowed:', why if limit is None else f'grind limit L{limit} ({why})')
        key = key or self.key_of(0)
        first, began, self.ground = self.mon(self.menu_slot(key)), self.seconds(), 0
        try:
            self.grind_on(level, key)
        finally:
            now, gym = self.mon(self.menu_slot(key)), self.config['gym']
            if self.ground:
                total = self.config.setdefault('ground', {}).setdefault(gym, [0, 0, 0])
                for i, v in enumerate((now['level'] - first['level'], self.ground, self.seconds() - began)):
                    total[i] += v
                self.keep_config()
                self.note(f"grinding for {gym}: {now['name']} L{first['level']} to L{now['level']}, {self.ground} battles; "
                          f'total for this gym: {total[0]} levels, {total[1]} battles, {total[2] // 60} min of play time')

    def grind_on(self, level, key):
        at, spent = self.grass(), False
        if self.plan(at) is None:
            return print('no wild Pokemon to reach on this map')
        for _ in range(4000):
            slot = self.menu_slot(key)
            mon = self.party()[slot]
            if mon['level'] >= level:
                return print(f"grind done: {mon['name']} L{mon['level']} HP {mon['hp']}/{mon['top']}")
            if spent or mon['hp'] <= mon['top'] * LOW_HP or mon['status'] == 'poisoned':
                print(f"  {mon['name']} L{mon['level']} HP {mon['hp']}/{mon['top']} {mon['status']}: going to heal")
                if not self.heal():
                    return
                spent = False
            if self.menu_slot(key):
                self.make_lead(self.menu_slot(key), quiet=True)
            self.last_mon = None
            self.resting = True
            ok = self.pace(at) and self.interrupted()
            self.ground += self.last_mon is not None
            self.resting = False
            if not ok:
                return print('grind stopped')
            if self.last_mon and self.key_of(0) == key:
                me = self.last_mon
                attacks = [me['pp'][i] for i, move in enumerate(me['moves'])
                           if move and self.get('B', 'gBattleMoves', move * 12 + 1)]
                spent = sum(attacks) <= 3
        print('grind gave up')

    def info(self):
        if self.in_battle():
            self.brief()
            print('  text:', self.text(self.mem('gDisplayedStringBattle', 300)).replace('\n', ' / '))
        elif self.in_overworld():
            x, y, facing, elev = self.player()
            print(f'{self.map_name(self.map_id())} at {x},{y} facing {facing} elevation {elev}',
                  '(has control)' if self.free() else '(busy: text, menu, script or fade)')
            if self.locked():
                print('  last text:', self.text(self.mem('gStringVar4', 1000)).replace('\n', ' / '))
            for i, raw, ox, oy in self.objects():
                if not raw[2] & 1:
                    print(f'  object {raw[8]} {self.gfx.get(raw[5], raw[5])} at {ox},{oy}')
        else:
            addr = self.get('I', 'gMain', 4) & ~1
            print('screen:', next((n for n, a in self.sym.items() if a == addr and not n.startswith('$')), hex(addr)))
        for i in range(0 if self.in_battle() else min(self.get('B', 'gPlayerPartyCount'), 6)):
            raw = self.mem('gPlayerParty', 100, i * 100)
            level, _, hp, top = struct.unpack_from('<BBHH', raw, 84)
            m = self.mon(i)
            moves = ', '.join(f"{self.move_name(v)} {m['pp'][n]}" for n, v in enumerate(m['moves']) if v)
            print(f'  party {i + 1}: {self.text(raw[8:18])} L{level} HP {hp}/{top} {self.status(raw)}({moves})')

    def show_map(self, radius):
        px, py = self.player()[:2]
        marks = {(w[0], w[1]): 'W' for w in self.warp_list()}
        marks.update({(x, y): 'o' for _, raw, x, y in self.objects() if not raw[2] & 1})
        marks[px, py] = '@'
        print(f'top-left is {px - radius},{py - radius}; @ you, o object, W warp, # solid, " grass, ~ other level, v^<> ledge')
        elev = self.player()[3]
        for y in range(py - radius, py + radius + 1):
            row = ''
            for x in range(px - radius, px + radius + 1):
                t = self.tile(x, y)
                if (x, y) in marks:
                    row += marks[x, y]
                elif not t:
                    row += ' '
                elif t[2] in LEDGES:
                    row += {'R': '>', 'L': '<', 'U': '^', 'D': 'v'}[LEDGES[t[2]]]
                elif t[0]:
                    row += '#'
                elif t[2] == 2:
                    row += '"'
                else:
                    row += '.' if t[1] in (0, 15, elev) else '~'
            print(f'{y:4} {row}')


def execute(g, line):
    cmd, *args = line.split()
    if cmd == 'press':
        for a in args:
            key, _, n = a.upper().partition('*')
            for _ in range(int(n or 1)):
                g.tap(key)
    elif cmd == 'hold':
        g.run(int(args[1]), sum(KEYS[k] for k in args[0].upper().split('+')))
        g.run(1)
    elif cmd == 'wait':
        g.run(int(args[0]))
    elif cmd == 'walk':
        return g.walk([(a[0].upper(), int(a[1:] or 1)) for a in args])
    elif cmd == 'face':
        if not g.face(args[0][0].upper()):
            print('could not turn')
    elif cmd == 'talkto':
        g.talkto(int(args[0]))
    elif cmd == 'goto':
        g.goto(tuple(int(v) for v in ' '.join(args).replace(',', ' ').split()))
    elif cmd == 'talk':
        g.talk(int(args[0]) if args else 200)
    elif cmd == 'fight':
        g.fight(int(args[0]) - 1 if args else None, int(args[1]) if len(args) > 1 else -1)
    elif cmd == 'run':
        g.fight('run')
    elif cmd == 'travel':
        g.travel(args[0], tuple(int(v) for v in args[1].split(',')) if len(args) > 1 else None)
    elif cmd == 'heal':
        g.heal()
    elif cmd == 'throw':
        g.throw()
    elif cmd == 'learn':
        g.learn(None if args[0] == 'none' else int(args[0]) - 1)
    elif cmd == 'type':
        g.type_name(line.split(None, 1)[1])
    elif cmd == 'intro':
        g.intro(*args)
    elif cmd == 'nickname':
        g.nickname(line.split(None, 1)[1])
    elif cmd == 'save':
        g.save_game(*args)
    elif cmd == 'check':
        g.check(tuple(int(v) for v in args[0].split(',')))
    elif cmd == 'catch':
        g.catch(args[0].replace('_', ' '), args[1] if len(args) > 1 else None, int(args[2]) if len(args) > 2 else 0)
    elif cmd == 'clear':
        g.clear(args)
    elif cmd == 'trainers':
        for name in args:
            print(f'  {name}:', g.trainers(g.find_map(name)))
    elif cmd == 'gym':
        g.aim(args[0])
    elif cmd == 'train':
        g.train(int(args[0]), [int(a) - 1 for a in args[1:]])
    elif cmd == 'bench':
        g.config['bench'] = args
        g.keep_config()
    elif cmd == 'teach':
        g.teach(args[0].upper(), g.slot_of(args[1]), int(args[2]) - 1 if len(args) > 2 else None)
    elif cmd == 'flash':
        g.flash()
    elif cmd == 'deposit':
        g.deposit(g.slot_of(args[0]))
    elif cmd == 'withdraw':
        g.withdraw(' '.join(args).replace('_', ' '))
    elif cmd == 'doors':
        g.doors()
    elif cmd == 'trashcans':
        g.trashcans()
    elif cmd == 'record':
        open(os.path.join(OUT, 'run'), 'w').write(args[0])
        print('recording in', os.path.relpath(os.path.dirname(g.folder('x')), ROOT))
    elif cmd == 'snap':
        g.snap(args[0])
    elif cmd == 'party':
        g.screen(1, args[0])
    elif cmd == 'milestone':
        g.milestone(args[0])
    elif cmd == 'log':
        g.note(line.split(None, 1)[1])
    elif cmd == 'menu':
        if g.start_menu(['pokedex', 'pokemon', 'bag', 'card', 'save', 'option'].index(args[0].lower())):
            g.tap('A')
            g.run(200)
    elif cmd == 'use':
        g.use_item(args[0].replace('_', ' '), g.slot_of(args[1]))
    elif cmd == 'switch':
        g.switch(int(args[0]) - 1)
    elif cmd == 'lead':
        g.make_lead(g.slot_of(args[0]))
    elif cmd == 'bag':
        g.show_bag()
    elif cmd == 'shop':
        g.shop()
    elif cmd == 'buy':
        g.shop([(a.partition('*')[0].replace('_', ' '), int(a.partition('*')[2] or 1)) for a in args])
    elif cmd == 'time':
        print(g.clock())
    elif cmd == 'hunt':
        g.hunt()
    elif cmd == 'grind':
        g.grind(int(args[0]))
    elif cmd == 'info':
        g.info()
    elif cmd == 'map':
        g.show_map(int(args[0]) if args else 8)
    elif cmd == 'warps':
        for x, y, _, _, num, group in g.warp_list():
            print(f'  {x},{y} -> {g.map_name((group, num))}')
    elif cmd == 'mark':
        g.save('mark-' + args[0])
    elif cmd == 'back':
        g.load('mark-' + args[0])
    elif cmd == 'shot':
        g.shot(*args)
    elif cmd == 'writesav':
        if not g.lib.pt_write_sav(g.core, args[0].encode()):
            die('could not write ' + args[0])
    elif cmd == 'read':
        addr = int(args[0], 0) if args[0][0].isdigit() else g.sym.get(args[0]) or die('no symbol ' + args[0])
        print(f'{addr:08x}:', g.mem(addr, int(args[1]) if len(args) > 1 else 4).hex(' '))
    else:
        die('unknown command ' + cmd)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('-s', '--session', default='main')
    ap.add_argument('commands', nargs='+')
    args = ap.parse_args()
    g = Game(args.session)
    commands = list(args.commands)
    first = commands[0].split()
    if first[0] == 'new':
        g.config = {'bench': []}
        g.keep_config()
        commands.pop(0)
    elif first[0] == 'sav':
        name, g.session = g.session, 'main'  # any session may start from the run's saves
        path = first[1] if '/' in first[1] else g.folder('saves', first[1].removesuffix('.sav') + '.sav')
        g.session = name
        if not g.lib.pt_load_sav(g.core, path.encode()):
            die('could not load ' + first[1])
        g.resume()
        commands.pop(0)
    elif first[0] != 'back':
        g.load(args.session)
    began = time.time()
    try:
        for line in commands:
            execute(g, line)
        g.save(args.session)
    finally:
        with open(g.folder('calls.tsv'), 'a') as f:
            f.write(f"{time.strftime('%F %T')}\t{time.time() - began:.1f}\t{'; '.join(args.commands)}\n")


if __name__ == '__main__':
    main()
