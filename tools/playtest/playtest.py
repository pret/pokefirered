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
  fight [MOVE [N]]    use move 1-4 for N turns (default: best move until it
                      ends, stopping at low HP or a new move)
  run                 flee from a wild battle
  travel MAP [X,Y]    walk to another map, battling on the way; stops for decisions
  heal                walk to the nearest Pokemon Center and heal
  hunt                walk in the grass here until a wild Pokemon appears
  learn SLOT          accept a new move, forgetting move 1-4 (`fight` declines it)
  throw               throw a ball at a wild Pokemon
  grind LEVEL         battle wild Pokemon here until the lead reaches LEVEL
  intro NAME RIVAL [GIRL]
                      after `new`: play Oak's introduction up to the bedroom
  type NAME           enter a name on the naming screen and confirm it
  nickname NAME       accept an offer to nickname a Pokemon (`fight` or B declines)
  save [FILE]         save in-game, and export the cartridge save to FILE
  time                in-game play time
  bag                 money and items
  menu ENTRY          open pokedex, pokemon, bag, card, save or option from Start
  use ITEM N          use an item on party member N, in the field or in battle
  switch N            in battle, change to party member N and stop at the next turn
  lead N              move party member N to the front, swapping places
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
import argparse, collections, contextlib, ctypes, hashlib, io, json, os, re, struct, subprocess, sys, zlib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, 'build', 'playtest')
ROM = os.path.join(ROOT, 'pokefirered.gba')
ELF = os.path.join(ROOT, 'pokefirered.elf')
SNAP = '/snap/mgba/current/usr'
SNAP_LIB = SNAP + '/lib/x86_64-linux-gnu'
CORE18 = '/snap/core18/current/lib/x86_64-linux-gnu'

KEYS = {k: 1 << i for i, k in enumerate('A B SELECT START RIGHT LEFT UP DOWN R L'.split())}
DIRS = {'D': ('DOWN', 0, 1, 1), 'U': ('UP', 0, -1, 2), 'L': ('LEFT', -1, 0, 3), 'R': ('RIGHT', 1, 0, 4)}
LEDGES = {0x38: 'R', 0x39: 'L', 0x3A: 'U', 0x3B: 'D'}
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
        self.last_mon, self.spotted = None, set()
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

    def load(self, name):
        path = self.path(name)
        if not os.path.exists(path):
            die(f'no session or checkpoint "{name}"; begin with `new` or `sav FILE`')
        # Savestates hold raw pointers into the ROM, so they break when it is rebuilt.
        if open(path + '.rom').read() != self.romhash:
            die(f'"{name}" belongs to a different ROM build; begin with `new` or `sav FILE`')
        if not self.lib.pt_load_state(self.core, path.encode()):
            die('could not load ' + path)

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
                    attack=struct.unpack_from('<H', raw, 2)[0], special=struct.unpack_from('<H', raw, 8)[0])

    def best_move(self, me, foe):
        """Strongest usable attack, judged only by what the player can see."""
        chart = self.mem('gTypeEffectiveness', 336)
        best = (0, None)
        for slot, move in enumerate(me['moves']):
            if not move or not me['pp'][slot]:
                continue
            effect, power, kind, accuracy = self.mem('gBattleMoves', 4, move * 12)
            if not power or effect in AVOID_EFFECTS:
                continue
            score = (40 if power == 1 else power) * (accuracy or 100)
            score *= (me['attack'] if kind < 9 else me['special']) * (1.5 if kind in me['types'] else 1)
            score *= 0.5 if effect in SLOW_EFFECTS else 1
            for i in range(0, 336, 3):
                if chart[i] == 0xFF:
                    break
                if chart[i] == kind and chart[i + 1] in foe['types']:
                    score *= chart[i + 2] / 10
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

    def send_next(self):
        """In the forced party menu, send out the highest-level healthy Pokemon."""
        self.run(30)
        mons = self.party()
        fit = [i for i, m in enumerate(mons) if m['hp'] and i]
        if not fit:
            return False
        want = max(fit, key=lambda i: mons[i]['level'])
        for _ in range(8):
            if self.get('b', 'gPartyMenu', 9) == want:
                break
            self.tap('DOWN')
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
        return any('trying to learn' in self.text(self.mem(b, 300)).replace('\n', ' ')
                   for b in ('gDisplayedStringBattle', 'gStringVar4'))

    def dismiss(self):
        """Clear text after a battle. False if something needs a decision."""
        seen = self.text(self.mem('gStringVar4', 1000))
        for _ in range(150):
            evolving = self.callback('CB2_EvolutionSceneUpdate')
            text = self.text(self.mem('gStringVar4', 1000))
            if self.in_overworld() and self.locked() and text != seen:
                seen = text
                print('  |', text.strip().replace('\n', '\n  | '))
            if self.free():
                self.run(8)
                if self.free():
                    return True
            if self.choosing() or (evolving and self.learning()):
                return False
            self.tap('A' if evolving else 'B')  # B would cancel an evolution
            self.run(20)
        return False

    def fight(self, slot=None, turns=-1, quiet=False, low='stop'):
        """Play a battle; slot None picks the best move. Returns how it ended.

        low says what to do when our HP drops low: 'stop' to ask, or 'run' (wild only).
        Text is dismissed with B, which also declines to switch.
        """
        if not self.await_battle():
            print('not in a battle')
            return 'none'
        # The first rival battle and the old man each have their own controller.
        move_menus = {a for name, addrs in self.copies.items() if name.endswith('HandleInputChooseMove') for a in addrs}
        flags = self.get('I', 'gBattleTypeFlags')
        ours = (0, 2) if flags & 1 else (0,)
        seen = self.text(self.mem('gDisplayedStringBattle', 300)).strip()
        if not self.asks(seen):
            seen = None  # otherwise the prompt was just answered; do not stop on it again
        healthy, idle, foe, me = {}, 0, None, None

        def stop(why):
            print('  your decision:', why)
            return 'stopped'

        while idle < 150:  # give up when the text stops changing
            idle += 1
            if not self.in_battle():
                outcome = self.get('B', 'gBattleOutcome')
                result = {1: 'won', 2: 'lost', 3: 'drew', 4: 'ran', 7: 'caught'}.get(outcome, str(outcome))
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
                if self.asks(text):
                    return stop(text.replace('\n', ' '))
            if self.callback('CB2_EvolutionSceneUpdate'):
                self.tap('A')  # B would cancel the evolution
                self.run(20)
                continue
            if self.callback('CB2_UpdatePartyMenu') and not self.fading():
                if not self.send_next():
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
                        self.info()
                        return 'turns'
                    me = self.battler(i)
                    is_low = me['hp'] <= me['top'] * LOW_HP
                    flee = slot == 'run' or (is_low and low == 'run' and not flags & 8)
                    if is_low and healthy.get(i) and not flee:
                        return stop(f"{me['name']} HP is low ({me['hp']}/{me['top']}); `fight` again to carry on")
                    healthy[i] = not is_low
                    if self.cursor_to('gActionSelectionCursor', 3 if flee else 0, i):
                        self.tap('A')
                        self.run(30)  # a stray B while the move menu opens would cancel it
                elif func in move_menus:
                    me = self.battler(i)
                    foe = next((f for f in map(self.battler, (1, 3)[:len(ours)]) if f['hp']), self.battler(1))
                    pick = self.best_move(me, foe) if slot is None else slot
                    if pick is None:
                        self.tap('B')
                        return stop(f"no useful attack against {foe['name']}")
                    if not me['pp'][pick]:
                        self.tap('B')
                        return stop('that move has no PP left')
                    if self.cursor_to('gMoveSelectionCursor', pick, i):
                        self.tap('A')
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
        flags, blocked = self.mem(save + 0xEE0, 0x120), set()
        loaded = {raw[8]: (x, y) for _, raw, x, y in self.objects()
                  if (raw[10], raw[9]) == ids and not raw[2] & 1 and not raw[1] & 0x20} if live else {}
        for i in range(count):
            raw = self.mem(save + 0x8E0 if live else objects, 24, i * 24)
            x, y, flag = *struct.unpack_from('<hh', raw, 4), struct.unpack_from('<H', raw, 20)[0]
            hidden = flag and flags[flag // 8] >> flag % 8 & 1
            stands = raw[9] <= 1 or 7 <= raw[9] <= 0x18
            if raw[2] != 0xFF and raw[0] not in loaded and not hidden and stands:
                blocked.add((x, y))
        blocked.update(loaded.values())
        return dict(w=w, h=h, rows=rows, attrs=attrs, links=joined, blocked=blocked,
                    warps={(x, y): (group, num, warp) for x, y, _, warp, num, group in warps}, warp_list=warps)

    def plan(self, goal, avoid=()):
        """Shortest route from here, over any number of maps, to a tile where goal(ids, x, y, tile)."""
        world = {}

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
                    if new and new not in came:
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
        for _ in range(4):
            if self.in_battle():
                self.run(60)
                wild = not self.get('I', 'gBattleTypeFlags') & 8
                mon = self.lead()
                weak = wild and mon and mon['hp'] <= mon['top'] * LOW_HP
                result = self.fight('run' if weak else None, quiet=True, low='run')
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
                    and abs(x - px) <= 7 and abs(y - py) <= 5 and key not in self.spotted:
                self.spotted.add(key)
                print(f'  in view: item ball, object {raw[8]} at {x},{y}')

    def follow(self, goal, what, careful=False, alert=False):
        """Walk to a goal across maps, fighting on the way. True on arrival."""
        avoid, stuck, blocked_at, scripts = set(), 0, None, set()
        path = self.plan(goal)
        first = self.party()[:1]
        alert, poisoned = alert or careful, {m['name'] for m in self.party() if m['status'] == 'poisoned'}
        careful = careful and first and first[0]['hp'] > first[0]['top'] * LOW_HP
        for _ in range(5000):
            if path is None:
                print(f'no walkable route to {what} from {self.map_name(self.map_id())} {self.player()[:2]}',
                      f'(blocked near {blocked_at})' if blocked_at else '(it may need an HM, an item or story progress)')
                return False
            if not path:
                return True
            d, after = path.pop(0)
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
            elif why and (not self.interrupted() or not self.fought and (self.map_id(), *self.player()[:2]) in scripts):
                # The same script twice in one place means that it is turning us back.
                print(f'stopped in {self.map_name(self.map_id())} at {self.player()[:2]}')
                return False
            else:
                stuck = 0
                if why and not self.fought:
                    scripts.add((self.map_id(), *self.player()[:2]))
                first = self.party()[:1]
                sick = {m['name'] for m in self.party() if m['hp'] and m['status'] == 'poisoned'}
                if sick - poisoned and alert:
                    print(f"  your decision: {', '.join(sick)} is poisoned and loses HP while walking; `use ANTIDOTE N`, `heal`, or `travel` again")
                    print(f'stopped in {self.map_name(self.map_id())} at {self.player()[:2]}')
                    return False
                if why and careful and first[0]['hp'] <= first[0]['top'] * LOW_HP:
                    print(f"  your decision: {first[0]['name']} HP is low ({first[0]['hp']}/{first[0]['top']}); `heal`, or `travel` again to press on")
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

    def travel(self, name, spot=None):
        ids = self.find_map(name)
        if self.follow(lambda at, x, y, _: at == ids and (not spot or (x, y) == spot), name, careful=True):
            print('arrived:', self.map_name(ids), self.player()[:2])
            return True

    def heal(self, alert=False):
        centers = {(g, i) for g, group in enumerate(self.maps) for i, n in enumerate(group) if n.endswith('PokemonCenter_1F')}
        if not self.follow(lambda at, *_: at in centers, 'a Pokemon Center', alert=alert):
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
            ok = self.talk(20) == 'choice'
            self.tap('A')
            for _ in range(6):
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
                return self.info()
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
        self.fight(turns=0)

    def key_of(self, slot):
        return self.mem('gPlayerParty', 8, slot * 100)  # personality and trainer ID

    def menu_slot(self, key):
        """Where a Pokemon is now: the battle party menu shows them in battle order."""
        return next(i for i in range(6) if self.key_of(i) == key)

    def switch(self, slot):
        if not 0 <= slot < len(self.party()):
            return print('no such party member')
        key = self.key_of(slot)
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
        if self.callback('CB2_UpdatePartyMenu'):
            print('cannot switch to that one')
            for _ in range(5):
                if not self.callback('CB2_UpdatePartyMenu'):
                    break
                self.tap('B')
                self.run(60)
        self.fight(turns=0)

    def use_item(self, name, slot):
        """Use something from the ITEMS pocket on a party member."""
        fighting, key = self.in_battle(), self.key_of(slot)
        stock = lambda: next((n for item, n in self.pockets()[1]['items'] if item == name), 0)
        before, order = stock(), [item for item, _ in self.pockets()[1]['items']]
        if not before:
            return print(f'no "{name}"; have:', ', '.join(order))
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
            return print('that item is not used on a Pokemon; take a screenshot')
        self.run(20)
        self.party_cursor(self.menu_slot(key))
        self.tap('A')
        for _ in range(30):
            self.run(40)
            if stock() < before:
                break
        print(f'used {name}' if stock() < before else f'{name} had no effect')
        self.run(120)
        if fighting:
            self.fight(turns=0)
        else:
            self.back_out()
            m = self.party()[slot]
            print(f"  {m['name']} HP {m['hp']}/{m['top']} {m['status']}")

    def learn(self, slot):
        """Accept a new move, forgetting move 0-3."""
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
        if self.in_battle():
            self.fight()
        else:
            self.dismiss()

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
        print('named', name)

    def intro(self, name, rival, gender='BOY'):
        """From power-on to the bedroom. Every default answer is the one we want."""
        names, girl = [name, rival], gender.upper() == 'GIRL'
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
        self.tap('START')
        self.run(40)
        for _ in range(10):
            if self.get('B', 'sStartMenuOrder', self.get('B', 'sStartMenuCursorPos')) == entry:
                return True
            self.tap('DOWN')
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

    def make_lead(self, slot):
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
        for _ in range(actions.index(1)):  # SWITCH comes after any field moves
            self.tap('DOWN')
        self.tap('A')
        self.run(30)
        self.party_cursor(0, 10)
        self.tap('A')
        self.run(90)
        self.back_out()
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
        if path and not self.lib.pt_write_sav(self.core, path.encode()):
            die('could not write ' + path)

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
            self.tap('A')
            how_many = 'Task_BuyHowManyDialogueHandleInput'
            if not self.until(lambda: self.task(how_many) is not None):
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

    def clock(self):
        return 'play time %d:%02d:%02d' % self.get('HBB', self.get('I', 'gSaveBlock2Ptr'), 0xE)

    def grind(self, level):
        at, spent = self.grass(), False
        if self.plan(at) is None:
            return print('no wild Pokemon to reach on this map')
        for _ in range(4000):
            mon = self.party()[0]
            if mon['level'] >= level:
                return print(f"grind done: {mon['name']} L{mon['level']} HP {mon['hp']}/{mon['top']}")
            if spent or mon['hp'] <= mon['top'] * LOW_HP or mon['status'] == 'poisoned':
                print(f"  {mon['name']} L{mon['level']} HP {mon['hp']}/{mon['top']} {mon['status']}: going to heal")
                if not self.heal():
                    return
                spent = False
            self.last_mon = None
            if not self.pace(at) or not self.interrupted():
                return print('grind stopped')
            if self.last_mon:
                me = self.last_mon
                attacks = [me['pp'][i] for i, move in enumerate(me['moves'])
                           if move and self.get('B', 'gBattleMoves', move * 12 + 1)]
                spent = sum(attacks) <= 3
        print('grind gave up')

    def info(self):
        if self.in_battle():
            print('in battle')
            for i, side in enumerate(('player', 'foe')):
                raw = self.mem('gBattleMons', 0x58, i * 0x58)
                hp, level, _, top = struct.unpack_from('<HBBH', raw, 0x28)
                print(f'  {side}: {self.text(raw[0x30:0x3B])} L{level} HP {hp}/{top} PP {list(raw[0x24:0x28])}')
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
        for i in range(min(self.get('B', 'gPlayerPartyCount'), 6)):
            raw = self.mem('gPlayerParty', 100, i * 100)
            level, _, hp, top = struct.unpack_from('<BBHH', raw, 84)
            print(f'  party {i + 1}: {self.text(raw[8:18])} L{level} HP {hp}/{top}', self.status(raw))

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
        g.heal(alert=True)
    elif cmd == 'throw':
        g.throw()
    elif cmd == 'learn':
        g.learn(int(args[0]) - 1)
    elif cmd == 'type':
        g.type_name(line.split(None, 1)[1])
    elif cmd == 'intro':
        g.intro(*args)
    elif cmd == 'nickname':
        g.nickname(line.split(None, 1)[1])
    elif cmd == 'save':
        g.save_game(*args)
    elif cmd == 'menu':
        if g.start_menu(['pokedex', 'pokemon', 'bag', 'card', 'save', 'option'].index(args[0].lower())):
            g.tap('A')
            g.run(200)
    elif cmd == 'use':
        g.use_item(args[0].replace('_', ' '), int(args[1]) - 1)
    elif cmd == 'switch':
        g.switch(int(args[0]) - 1)
    elif cmd == 'lead':
        g.make_lead(int(args[0]) - 1)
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
        commands.pop(0)
    elif first[0] == 'sav':
        if not g.lib.pt_load_sav(g.core, first[1].encode()):
            die('could not load ' + first[1])
        g.resume()
        commands.pop(0)
    elif first[0] != 'back':
        g.load(args.session)
    for line in commands:
        execute(g, line)
    g.save(args.session)


if __name__ == '__main__':
    main()
