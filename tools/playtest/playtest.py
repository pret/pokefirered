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
  fight [MOVE [N]]    use move 1-4 for N turns (default: move 1 until it ends)
  talkto ID           walk up to an object listed by `info` and talk to it
  info                map, position, party, battle, last text
  map [R]             ASCII view of radius R around the player
  warps               exits on this map
  mark NAME           checkpoint the session
  back NAME           return to a checkpoint
  shot [FILE]         screenshot (default build/playtest/SESSION.png)
  read SYMBOL [N]     hex dump N bytes at a symbol or address
"""
import argparse, collections, ctypes, glob, hashlib, json, os, re, struct, subprocess, sys, zlib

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
                i += {4: 4, 0xB: 3, 0x10: 3}.get(raw[i + 1] if i + 1 < len(raw) else 0, 2 if raw[i + 1:i + 2] in (b'\7', b'\x09', b'\x0a', b'\x0f', b'\x15', b'\x16', b'\x17', b'\x18') else 3)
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
                                'Task_ShopMenu', 'Task_StartMenuHandleInput') for a in self.copies[n]}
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
            self.run(1, key)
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

    def talkto(self, local_id):
        for _ in range(200):
            spot = next(((x, y) for _, raw, x, y in self.objects()
                         if raw[8] == local_id and (raw[10], raw[9]) == self.map_id() and not raw[2] & 1), None)
            if not spot:
                return print('no such object nearby')
            x, y = self.player()[:2]
            paths = []
            for d, (_, dx, dy, _) in DIRS.items():
                if (x + dx, y + dy) == spot:
                    if self.face(d):
                        self.talk(60)
                        if self.last_talk:
                            return
                    break
                path = self.find_path((spot[0] - dx, spot[1] - dy))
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
                return print('  waiting for a choice:', self.choosing())
            self.tap('A')
            self.run(20)
            if self.in_battle():
                return print('battle started')
            if not self.in_overworld():
                return print('left the overworld screen')
            text = self.text(self.mem('gStringVar4', 1000))
            self.last_talk |= self.locked()
            if self.locked() and text != seen:
                seen = text
                print('  |', text.strip().replace('\n', '\n  | '))
            if self.free():
                return
        print('still busy after', limit, 'presses (long cutscene?)')

    def cursor_to(self, symbol, slot):
        """Move a 2x2 battle menu cursor (0 1 / 2 3)."""
        for bit, back, forward in ((1, 'LEFT', 'RIGHT'), (2, 'UP', 'DOWN')):
            if (self.get('B', symbol) ^ slot) & bit:
                self.tap(forward if slot & bit else back)
        return self.get('B', symbol) == slot

    def fight(self, slot, turns):
        """Use one move each turn; text is dismissed with B, which also declines prompts."""
        seen = None
        if not self.in_battle():
            return print('not in a battle')
        # The first rival battle and the old man each have their own controller.
        move_menus = {a for name, addrs in self.copies.items() if name.endswith('HandleInputChooseMove') for a in addrs}
        idle = 0
        while idle < 150:  # give up when the text stops changing
            idle += 1
            if not self.in_battle():
                self.settle()
                outcome = self.get('B', 'gBattleOutcome')
                return print('battle over:', {1: 'won', 2: 'lost', 3: 'drew', 4: 'ran', 7: 'caught'}.get(outcome, outcome))
            text = self.text(self.mem('gDisplayedStringBattle', 300)).strip()
            if text != seen:
                seen = text
                idle = 0
                if ' ' in text and not text.startswith(('TYPE/', 'What will')):  # skip menu labels
                    print('  |', text.replace('\n', ' / '))
            func = self.get('I', 'gBattlerControllerFuncs') & ~1
            if func in self.copies['HandleInputChooseAction']:
                if turns == 0:
                    return self.info()
                if self.cursor_to('gActionSelectionCursor', 0):
                    self.tap('A')
                    self.run(30)  # a stray B while the move menu opens would cancel it
            elif func in move_menus:
                if self.cursor_to('gMoveSelectionCursor', slot):
                    self.tap('A')
                    turns -= 1
            else:
                self.tap('B')
            self.run(10)
        print('stuck; take a screenshot')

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
            print(f'  party {i + 1}: {self.text(raw[8:18])} L{level} HP {hp}/{top}')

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
        g.talk(int(args[0]) if args else 60)
    elif cmd == 'fight':
        g.fight(int(args[0]) - 1 if args else 0, int(args[1]) if len(args) > 1 else -1)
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
