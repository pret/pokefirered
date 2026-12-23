#!/usr/bin/env python3
"""
xp_curve_report.py - FireRed decomp experience / level-curve report.

Reads trainer parties, trainer placement (map scripts + map.json), species exp
yields and wild encounter tables straight from a pokefirered checkout, then
writes one self-contained interactive HTML page (no network, no dependencies).

Usage:
    python3 xp_curve_report.py --repo ~/repos/pokefirered --out vanilla_xp.html
    python3 xp_curve_report.py --repo . --out xp-difficulty-curves/dev.html --title "dev branch"

Model (mirrors src/battle_script_commands.c, getexp):
    exp per KO  = expYield * level / 7          (integer division)
    trainer KO  = that * 150 / 100              (BATTLE_TYPE_TRAINER bonus)
    No Lucky Egg, no traded-mon bonus, no Exp. Share. Exp is treated as one
    pool split evenly across the party (the per-participant split in getexp
    makes this exact up to rounding when the party rotates evenly).

Progression (which maps belong to which segment) lives in SEGMENTS below.
Edit it when you add or move trainers; the script warns about any trainer
it finds that no area claims.
"""

import argparse
import datetime as _dt
import glob
import json
import os
import re
import subprocess
import sys

# --------------------------------------------------------------------------
# Progression config
#   maps   : map folder names under data/maps (glob patterns allowed) whose
#            trainers count toward the area
#   only   : regexes; keep only trainer constants matching one of them
#   exclude: regexes; drop trainer constants matching one of them
#   wild   : MAP_* ids from src/data/wild_encounters.json (FireRed tables)
#   kind   : "leader" marks the gym leader that opens a segment
#   sevii  : True -> hidden when the Sevii toggle is off
# A segment runs from its opening leader (inclusive) up to, but excluding,
# the next leader.  `boss` lists the trainer(s) that end the segment.
# --------------------------------------------------------------------------
LEADER = r"^TRAINER_LEADER_"
# Trainers standing on water-locked tiles of early routes. Surf needs Koga's badge,
# so they are counted right after Koga instead of with the rest of their route.
SURF_GATED = r"^TRAINER_(LASS_CRISSY|POKEMANIAC_MARK)$"

SEGMENTS = [
    {"id": "00", "name": "Pallet → Pewter", "boss": ["TRAINER_LEADER_BROCK"], "areas": [
        {"name": "Oak's Lab (rival)", "maps": ["PalletTown_ProfessorOaksLab"]},
        {"name": "Route 1", "wild": ["MAP_ROUTE1"]},
        {"name": "Route 22 (rival, early)", "maps": ["Route22"], "only": [r"RIVAL_ROUTE22_EARLY"], "wild": ["MAP_ROUTE22"]},
        {"name": "Route 2", "maps": ["Route2"], "wild": ["MAP_ROUTE2"]},
        {"name": "Viridian Forest", "maps": ["ViridianForest"], "wild": ["MAP_VIRIDIAN_FOREST"]},
        {"name": "Pewter Gym trainers", "maps": ["PewterCity_Gym"], "exclude": [LEADER]},
    ]},
    {"id": "01", "name": "Pewter → Cerulean", "boss": ["TRAINER_LEADER_MISTY"], "areas": [
        {"name": "Brock", "kind": "leader", "maps": ["PewterCity_Gym"], "only": [LEADER]},
        {"name": "Route 3", "maps": ["Route3"], "wild": ["MAP_ROUTE3"]},
        {"name": "Mt. Moon", "maps": ["MtMoon_*"], "wild": ["MAP_MT_MOON_1F", "MAP_MT_MOON_B1F", "MAP_MT_MOON_B2F"]},
        {"name": "Route 4", "maps": ["Route4"], "exclude": [SURF_GATED], "wild": ["MAP_ROUTE4"]},
        {"name": "Cerulean City (rival + Rocket)", "maps": ["CeruleanCity"]},
        {"name": "Route 24 (Nugget Bridge)", "maps": ["Route24"], "wild": ["MAP_ROUTE24"]},
        {"name": "Route 25", "maps": ["Route25"], "wild": ["MAP_ROUTE25"]},
        {"name": "Cerulean Gym trainers", "maps": ["CeruleanCity_Gym"], "exclude": [LEADER]},
    ]},
    {"id": "02", "name": "Cerulean → Vermilion", "boss": ["TRAINER_LEADER_LT_SURGE"], "areas": [
        {"name": "Misty", "kind": "leader", "maps": ["CeruleanCity_Gym"], "only": [LEADER]},
        {"name": "Route 5", "maps": ["Route5"], "wild": ["MAP_ROUTE5"]},
        {"name": "Route 6", "maps": ["Route6"], "wild": ["MAP_ROUTE6"]},
        {"name": "S.S. Anne", "maps": ["SSAnne_*"]},
        {"name": "Route 11", "maps": ["Route11"], "wild": ["MAP_ROUTE11"]},
        {"name": "Diglett's Cave", "wild": ["MAP_DIGLETTS_CAVE_B1F"]},
        {"name": "Vermilion Gym trainers", "maps": ["VermilionCity_Gym"], "exclude": [LEADER]},
    ]},
    {"id": "03", "name": "Vermilion → Celadon", "boss": ["TRAINER_LEADER_ERIKA"], "areas": [
        {"name": "Lt. Surge", "kind": "leader", "maps": ["VermilionCity_Gym"], "only": [LEADER]},
        {"name": "Route 9", "maps": ["Route9"], "wild": ["MAP_ROUTE9"]},
        {"name": "Route 10", "maps": ["Route10"], "exclude": [SURF_GATED], "wild": ["MAP_ROUTE10"]},
        {"name": "Rock Tunnel", "maps": ["RockTunnel_*"], "wild": ["MAP_ROCK_TUNNEL_1F", "MAP_ROCK_TUNNEL_B1F"]},
        {"name": "Route 8", "maps": ["Route8"], "wild": ["MAP_ROUTE8"]},
        {"name": "Route 7", "maps": ["Route7"], "wild": ["MAP_ROUTE7"]},
        {"name": "Celadon Gym trainers", "maps": ["CeladonCity_Gym"], "exclude": [LEADER]},
    ]},
    {"id": "04", "name": "Celadon → Fuchsia", "boss": ["TRAINER_LEADER_KOGA"], "areas": [
        {"name": "Erika", "kind": "leader", "maps": ["CeladonCity_Gym"], "only": [LEADER]},
        {"name": "Rocket Hideout", "maps": ["CeladonCity_GameCorner", "RocketHideout_*"]},
        {"name": "Pokémon Tower", "maps": ["PokemonTower_*"],
         "wild": ["MAP_POKEMON_TOWER_3F", "MAP_POKEMON_TOWER_4F", "MAP_POKEMON_TOWER_5F", "MAP_POKEMON_TOWER_6F", "MAP_POKEMON_TOWER_7F"]},
        {"name": "Route 12", "maps": ["Route12"], "wild": ["MAP_ROUTE12"]},
        {"name": "Route 13", "maps": ["Route13"], "wild": ["MAP_ROUTE13"]},
        {"name": "Route 14", "maps": ["Route14"], "wild": ["MAP_ROUTE14"]},
        {"name": "Route 15", "maps": ["Route15"], "wild": ["MAP_ROUTE15"]},
        {"name": "Route 16", "maps": ["Route16"], "wild": ["MAP_ROUTE16"]},
        {"name": "Route 17 (Cycling Road)", "maps": ["Route17"], "wild": ["MAP_ROUTE17"]},
        {"name": "Route 18", "maps": ["Route18"], "wild": ["MAP_ROUTE18"]},
        {"name": "Fuchsia Gym trainers", "maps": ["FuchsiaCity_Gym"], "exclude": [LEADER]},
    ]},
    {"id": "05", "name": "Fuchsia → Saffron", "boss": ["TRAINER_LEADER_SABRINA"], "areas": [
        {"name": "Koga", "kind": "leader", "maps": ["FuchsiaCity_Gym"], "only": [LEADER]},
        {"name": "Surf-gated (Routes 4, 10)", "maps": ["Route4", "Route10"], "only": [SURF_GATED]},
        {"name": "Silph Co.", "maps": ["SilphCo_*"]},
        {"name": "Fighting Dojo", "maps": ["SaffronCity_Dojo"]},
        {"name": "Saffron Gym trainers", "maps": ["SaffronCity_Gym"], "exclude": [LEADER]},
    ]},
    {"id": "06", "name": "Saffron → Cinnabar", "boss": ["TRAINER_LEADER_BLAINE"], "areas": [
        {"name": "Sabrina", "kind": "leader", "maps": ["SaffronCity_Gym"], "only": [LEADER]},
        {"name": "Route 19", "maps": ["Route19"], "wild": ["MAP_ROUTE19"]},
        {"name": "Route 20", "maps": ["Route20"], "wild": ["MAP_ROUTE20"]},
        {"name": "Seafoam Islands", "maps": ["SeafoamIslands_*"],
         "wild": ["MAP_SEAFOAM_ISLANDS_1F", "MAP_SEAFOAM_ISLANDS_B1F", "MAP_SEAFOAM_ISLANDS_B2F", "MAP_SEAFOAM_ISLANDS_B3F", "MAP_SEAFOAM_ISLANDS_B4F"]},
        {"name": "Route 21", "maps": ["Route21_North", "Route21_South"], "wild": ["MAP_ROUTE21_NORTH", "MAP_ROUTE21_SOUTH"]},
        {"name": "Pokémon Mansion", "maps": ["PokemonMansion_*"],
         "wild": ["MAP_POKEMON_MANSION_1F", "MAP_POKEMON_MANSION_2F", "MAP_POKEMON_MANSION_3F", "MAP_POKEMON_MANSION_B1F"]},
        {"name": "Cinnabar Gym trainers", "maps": ["CinnabarIsland_Gym"], "exclude": [LEADER]},
    ]},
    {"id": "07", "name": "Cinnabar → Viridian", "boss": ["TRAINER_LEADER_GIOVANNI"], "areas": [
        {"name": "Blaine", "kind": "leader", "maps": ["CinnabarIsland_Gym"], "only": [LEADER]},
        {"name": "Kindle Road", "sevii": True, "maps": ["OneIsland_KindleRoad"], "wild": ["MAP_ONE_ISLAND_KINDLE_ROAD"]},
        {"name": "Treasure Beach", "sevii": True, "maps": ["OneIsland_TreasureBeach"], "wild": ["MAP_ONE_ISLAND_TREASURE_BEACH"]},
        {"name": "Mt. Ember (exterior)", "sevii": True, "maps": ["MtEmber_Exterior"], "wild": ["MAP_MT_EMBER_EXTERIOR"]},
        {"name": "Three Island (bikers)", "sevii": True, "maps": ["ThreeIsland"]},
        {"name": "Bond Bridge", "sevii": True, "maps": ["ThreeIsland_BondBridge"], "wild": ["MAP_THREE_ISLAND_BOND_BRIDGE"]},
        {"name": "Berry Forest", "sevii": True, "maps": ["ThreeIsland_BerryForest"], "wild": ["MAP_THREE_ISLAND_BERRY_FOREST"]},
        {"name": "Viridian Gym trainers", "maps": ["ViridianCity_Gym"], "exclude": [LEADER]},
    ]},
    {"id": "08", "name": "Viridian → Champion", "final": True,
     "boss": ["TRAINER_CHAMPION_FIRST_SQUIRTLE", "TRAINER_CHAMPION_FIRST_BULBASAUR", "TRAINER_CHAMPION_FIRST_CHARMANDER"], "areas": [
        {"name": "Giovanni", "kind": "leader", "maps": ["ViridianCity_Gym"], "only": [LEADER]},
        {"name": "Route 22 (rival, late)", "maps": ["Route22"], "only": [r"RIVAL_ROUTE22_LATE"]},
        {"name": "Route 23", "maps": ["Route23"], "wild": ["MAP_ROUTE23"]},
        {"name": "Victory Road", "maps": ["VictoryRoad_*"], "wild": ["MAP_VICTORY_ROAD_1F", "MAP_VICTORY_ROAD_2F", "MAP_VICTORY_ROAD_3F"]},
        {"name": "Lorelei", "kind": "elite", "maps": ["PokemonLeague_LoreleisRoom"]},
        {"name": "Bruno", "kind": "elite", "maps": ["PokemonLeague_BrunosRoom"]},
        {"name": "Agatha", "kind": "elite", "maps": ["PokemonLeague_AgathasRoom"]},
        {"name": "Lance", "kind": "elite", "maps": ["PokemonLeague_LancesRoom"]},
        {"name": "Champion", "kind": "leader", "maps": ["PokemonLeague_ChampionsRoom"]},
    ]},
]

# Trainers found in scripts but deliberately not counted.  (regex, reason, match on)
EXCLUDE = [
    (r"^TRAINER_ELITE_FOUR_\w+_2$", "Elite Four rematch (postgame)", "trainer"),
    (r"^TRAINER_CHAMPION_REMATCH_", "Champion rematch (postgame)", "trainer"),
    (r"^TRAINER_TEAM_ROCKET_GRUNT_4[34]$", "Mt. Ember Rockets, Ruby quest (postgame)", "trainer"),
    (r"^(Four|Five|Six|Seven)Island", "Sevii Islands 4-7 (postgame)", "map"),
]

# Rival / champion parties are keyed by the RIVAL's starter. Player pick -> rival pick.
RIVAL_FOR_PLAYER = {"BULBASAUR": "CHARMANDER", "CHARMANDER": "SQUIRTLE", "SQUIRTLE": "BULBASAUR"}
VARIANT_RE = re.compile(r"_(SQUIRTLE|BULBASAUR|CHARMANDER)$")

TRAINER_BATTLE_RE = re.compile(r"\btrainerbattle_(single|double|no_intro|earlyrival)\s+(TRAINER_\w+)")


# --------------------------------------------------------------------------
# Parsers
# --------------------------------------------------------------------------
def read(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def nice_text(s):
    """Game text like 'BUG CATCHER' -> 'Bug Catcher' (keeps PKMN/TM-ish tokens readable)."""
    words = []
    for w in s.split(" "):
        if w in ("PKMN", "PKMN."):
            words.append("Pkmn")
        else:
            words.append(w[:1].upper() + w[1:].lower())
    return " ".join(words).replace("Mr. mime", "Mr. Mime").replace("Farfetch’d", "Farfetch'd")


def parse_text_table(path, key_prefix):
    out = {}
    for m in re.finditer(r"\[(" + key_prefix + r"\w+)\]\s*=\s*_\(\"(.*?)\"\)", read(path)):
        out[m.group(1)] = nice_text(m.group(2))
    return out


def parse_species(repo):
    text = read(os.path.join(repo, "src/data/pokemon/species_info.h"))
    out = {}
    starts = [(m.start(), m.group(1)) for m in re.finditer(r"\[(SPECIES_\w+)\]\s*=", text)]
    for i, (pos, sp) in enumerate(starts):
        end = starts[i + 1][0] if i + 1 < len(starts) else len(text)
        body = text[pos:end]
        y = re.search(r"\.expYield\s*=\s*(\d+)", body)
        g = re.search(r"\.growthRate\s*=\s*(GROWTH_\w+)", body)
        if y:
            out[sp] = {"expYield": int(y.group(1)), "growth": g.group(1) if g else None}
    return out


def parse_parties(repo):
    text = read(os.path.join(repo, "src/data/trainer_parties.h"))
    out = {}
    for m in re.finditer(r"static const struct \w+ (sParty_\w+)\[\]\s*=\s*\{(.*?)\};", text, re.S):
        body = m.group(2)
        # every mon entry has exactly one .lvl and one .species, in order
        lvls = [int(x) for x in re.findall(r"\.lvl\s*=\s*(\d+)", body)]
        sps = re.findall(r"\.species\s*=\s*(SPECIES_\w+)", body)
        if len(lvls) != len(sps):
            print(f"warning: {m.group(1)}: {len(lvls)} levels vs {len(sps)} species", file=sys.stderr)
        out[m.group(1)] = list(zip(sps, lvls))
    return out


def parse_trainers(repo):
    text = read(os.path.join(repo, "src/data/trainers.h"))
    out = {}
    starts = [(m.start(), m.group(1)) for m in re.finditer(r"\[(TRAINER_\w+)\]\s*=\s*\{", text)]
    for i, (pos, tid) in enumerate(starts):
        end = starts[i + 1][0] if i + 1 < len(starts) else len(text)
        body = text[pos:end]
        cls = re.search(r"\.trainerClass\s*=\s*(TRAINER_CLASS_\w+)", body)
        name = re.search(r"\.trainerName\s*=\s*_\(\"(.*?)\"\)", body)
        party = re.search(r"\.party\s*=\s*\w+\((sParty_\w+)\)", body)
        dbl = re.search(r"\.doubleBattle\s*=\s*(\w+)", body)
        out[tid] = {
            "cls": cls.group(1) if cls else "",
            "name": name.group(1) if name else "",
            "party": party.group(1) if party else None,
            "double": bool(dbl and dbl.group(1) == "TRUE"),
        }
    return out


def find_trainer_maps(repo):
    """trainer constant -> set(map folder) for every non-rematch trainerbattle."""
    label_trainers, label_file = {}, {}
    for f in glob.glob(os.path.join(repo, "data", "**", "*.inc"), recursive=True):
        cur = None
        for line in read(f).splitlines():
            m = re.match(r"^(\w+)::?", line)
            if m:
                cur = m.group(1)
                label_file[cur] = f
            m = TRAINER_BATTLE_RE.search(line)
            if m and cur:
                label_trainers.setdefault(cur, []).append(m.group(2))
    script_map, map_ids = {}, {}
    for f in glob.glob(os.path.join(repo, "data", "maps", "*", "map.json")):
        d = json.loads(read(f))
        folder = os.path.basename(os.path.dirname(f))
        map_ids[folder] = d.get("id")
        for o in d.get("object_events", []):
            if o.get("script"):
                script_map.setdefault(o["script"], folder)
    maps_dir = os.path.join(repo, "data", "maps") + os.sep
    t2m = {}
    for label, tids in label_trainers.items():
        f = label_file[label]
        if f.startswith(maps_dir):
            folder = f[len(maps_dir):].split(os.sep)[0]
        else:
            folder = script_map.get(label) or "?" + label
        for t in tids:
            t2m.setdefault(t, set()).add(folder)
    return t2m, map_ids


def parse_wild(repo):
    d = json.loads(read(os.path.join(repo, "src/data/wild_encounters.json")))
    out = {}
    for grp in d["wild_encounter_groups"]:
        rates = {fld["type"]: fld["encounter_rates"] for fld in grp.get("fields", [])}
        for e in grp["encounters"]:
            if not e.get("base_label", "").endswith("FireRed"):
                continue
            out[e["map"]] = {k: (e[k]["mons"], rates.get(k)) for k in ("land_mons", "water_mons") if k in e}
    return out


def git_info(repo):
    def run(*a):
        try:
            return subprocess.check_output(["git", "-C", repo, *a], stderr=subprocess.DEVNULL, text=True).strip()
        except Exception:
            return ""
    return {"commit": run("rev-parse", "HEAD"), "branch": run("rev-parse", "--abbrev-ref", "HEAD"),
            "dirty": bool(run("status", "--porcelain", "--untracked-files=no"))}


# --------------------------------------------------------------------------
# Exp math
# --------------------------------------------------------------------------
def ko_exp(expYield, level, trainer):
    e = expYield * level // 7
    return e * 150 // 100 if trainer else e


def growth_tables():
    """Mirrors src/data/pokemon/experience_tables.h (C integer division)."""
    def cdiv(a, b):  # C truncation toward zero
        q = abs(a) // abs(b)
        return q if (a >= 0) == (b > 0) else -q

    f = {
        "Medium Fast": lambda n: n ** 3,
        "Medium Slow": lambda n: cdiv(6 * n ** 3, 5) - 15 * n * n + 100 * n - 140,
        "Fast": lambda n: cdiv(4 * n ** 3, 5),
        "Slow": lambda n: cdiv(5 * n ** 3, 4),
        "Erratic": lambda n: (cdiv((100 - n) * n ** 3, 50) if n <= 50 else cdiv((150 - n) * n ** 3, 100) if n <= 68
                              else cdiv(cdiv(1911 - 10 * n, 3) * n ** 3, 500) if n <= 98 else cdiv((160 - n) * n ** 3, 100)),
        "Fluctuating": lambda n: (cdiv((cdiv(n + 1, 3) + 24) * n ** 3, 50) if n <= 15 else cdiv((n + 14) * n ** 3, 50) if n <= 36
                                  else cdiv((cdiv(n, 2) + 32) * n ** 3, 50)),
    }
    return {k: [0, 1] + [fn(n) for n in range(2, 101)] for k, fn in f.items()}


def wild_summary(wild, map_ids):
    """Rate-weighted average exp for one wild KO, level uniform over [min,max]."""
    res = {}
    for kind in ("land_mons", "water_mons"):
        per_map = []
        lo, hi, species = 999, 0, {}
        for mid in map_ids:
            ent = wild.get(mid, {}).get(kind)
            if not ent:
                continue
            mons, rates = ent
            tot_rate, acc = 0, 0.0
            for slot, mon in enumerate(mons):
                r = rates[slot] if rates and slot < len(rates) else 1
                lv = range(mon["min_level"], mon["max_level"] + 1)
                y = SPECIES[mon["species"]]["expYield"]
                acc += r * sum(ko_exp(y, L, False) for L in lv) / len(lv)
                tot_rate += r
                lo, hi = min(lo, mon["min_level"]), max(hi, mon["max_level"])
                species[mon["species"]] = species.get(mon["species"], 0) + r
            per_map.append(acc / tot_rate)
        if per_map:
            top = sorted(species.items(), key=lambda kv: -kv[1])[:4]
            res["land" if kind == "land_mons" else "water"] = {
                "avg": round(sum(per_map) / len(per_map), 1), "min": lo, "max": hi,
                "top": [SPECIES_NAMES.get(s, s) for s, _ in top]}
    return res


# --------------------------------------------------------------------------
def build(repo):
    global SPECIES, SPECIES_NAMES
    SPECIES = parse_species(repo)
    SPECIES_NAMES = parse_text_table(os.path.join(repo, "src/data/text/species_names.h"), "SPECIES_")
    class_names = parse_text_table(os.path.join(repo, "src/data/text/trainer_class_names.h"), "TRAINER_CLASS_")
    parties = parse_parties(repo)
    tdefs = parse_trainers(repo)
    t2m, _ = find_trainer_maps(repo)
    wild = parse_wild(repo)
    folders = sorted(os.listdir(os.path.join(repo, "data", "maps")))

    def trainer_record(tid):
        d = tdefs.get(tid)
        if not d or not d["party"] or d["party"] not in parties:
            return None
        mons = []
        for sp, lv in parties[d["party"]]:
            y = SPECIES.get(sp, {}).get("expYield", 0)
            mons.append({"sp": SPECIES_NAMES.get(sp, sp), "lvl": lv, "exp": ko_exp(y, lv, True)})
        vm = VARIANT_RE.search(tid) if re.search(r"RIVAL|CHAMPION", tid) else None
        return {"id": tid, "cls": class_names.get(d["cls"], d["cls"]), "name": nice_text(d["name"]) if d["name"] else "",
                "double": d["double"], "variant": vm.group(1) if vm else None, "mons": mons,
                "exp": sum(m["exp"] for m in mons), "maps": sorted(t2m.get(tid, []))}

    claimed = {}
    segs_out = []
    for seg in SEGMENTS:
        areas = []
        for a in seg["areas"]:
            mapset = set()
            for pat in a.get("maps", []):
                rx = re.compile("^" + re.escape(pat).replace(r"\*", ".*") + "$")
                mapset.update(f for f in folders if rx.match(f))
            tids = []
            for tid, ms in sorted(t2m.items()):
                if not (ms & mapset):
                    continue
                if a.get("only") and not any(re.search(p, tid) for p in a["only"]):
                    continue
                if a.get("exclude") and any(re.search(p, tid) for p in a["exclude"]):
                    continue
                if any(kind == "trainer" and re.search(rx, tid) for rx, _, kind in EXCLUDE):
                    continue
                if tid in claimed:
                    print(f"warning: {tid} claimed by both '{claimed[tid]}' and '{a['name']}'", file=sys.stderr)
                    continue
                claimed[tid] = a["name"]
                tids.append(tid)
            areas.append({"name": a["name"], "kind": a.get("kind", "area"), "sevii": bool(a.get("sevii")),
                          "trainers": tids, "wild": wild_summary(wild, a.get("wild", []))})
        segs_out.append({"id": seg["id"], "name": seg["name"], "boss": seg["boss"], "final": bool(seg.get("final")),
                         "areas": areas})

    trainers, excluded = {}, []
    for tid in sorted(t2m):
        rec = trainer_record(tid)
        if rec is None:
            continue
        if tid in claimed:
            trainers[tid] = rec
            continue
        reason = None
        for rx, why, kind in EXCLUDE:
            if (kind == "trainer" and re.search(rx, tid)) or (kind == "map" and any(re.search(rx, m) for m in rec["maps"])):
                reason = why
                break
        if reason is None:
            reason = "UNASSIGNED - no area in SEGMENTS claims this map"
            print(f"warning: unassigned trainer {tid} on {', '.join(rec['maps'])}", file=sys.stderr)
        rec["reason"] = reason
        excluded.append(rec)
    for seg in SEGMENTS:
        for b in seg["boss"]:
            if b not in trainers:
                print(f"warning: boss {b} of segment {seg['id']} is not counted in any area", file=sys.stderr)

    return {"segments": segs_out, "trainers": trainers, "excluded": excluded, "growth": growth_tables(),
            "rivalFor": RIVAL_FOR_PLAYER}


def main():
    ap = argparse.ArgumentParser(description="Generate an interactive exp/level-curve report for a pokefirered checkout.")
    ap.add_argument("--repo", default=".", help="path to the pokefirered checkout (default: current directory)")
    ap.add_argument("--out", default="xp_curve.html", help="output HTML path/filename (default: xp_curve.html)")
    ap.add_argument("--title", default=None, help="page title (default: derived from branch name)")
    ap.add_argument("--json", default=None, help="also write the computed data as JSON to this path")
    args = ap.parse_args()

    repo = os.path.abspath(os.path.expanduser(args.repo))
    if not os.path.isfile(os.path.join(repo, "src/data/trainers.h")):
        sys.exit(f"error: {repo} does not look like a pokefirered checkout (src/data/trainers.h missing)")

    data = build(repo)
    gi = git_info(repo)
    data["meta"] = {
        "title": args.title or f"FireRed exp curve — {gi['branch'] or os.path.basename(repo)}",
        "repo": os.path.basename(repo), **gi,
        "generated": _dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
    }

    template = TEMPLATE
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html = template.replace("__TITLE__", data["meta"]["title"]).replace("__DATA__", payload)

    out = os.path.abspath(os.path.expanduser(args.out))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(html)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1, ensure_ascii=False)

    n_t = len(data["trainers"])
    print(f"wrote {out}  ({n_t} trainers counted incl. all rival variants, {len(data['excluded'])} not counted)")


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<meta name="claude:search" content="Interactive report of experience available from every trainer battle in Pokémon FireRed, grouped into gym-to-gym segments. Shows an estimated party level curve against enemy levels, per-segment exp totals and per-route trainer parties. Adjustable starter, party size, growth rate and wild battles. A game-balance and pacing chart for ROM hacking.">
<style>
.viz-root{
  color-scheme:light;
  --surface-0:#f6f6f4; --surface-1:#ffffff; --surface-2:#f0f0ee;
  --band:#f3f3f1; --band-sel:#e3edfb; --line:#e2e2df; --grid:#ececea;
  --text-primary:#191919; --text-secondary:#666666; --text-tertiary:#8a8a8a;
  --series-1:#257de0; --series-2:#f47230; --series-3:#00b894;
  --accent-bg:#eaf2fd; --warn:#b35c00;
}
@media (prefers-color-scheme: dark){
  :root:where(:not([data-theme="light"])) .viz-root{
    color-scheme:dark;
    --surface-0:#111111; --surface-1:#191919; --surface-2:#222222;
    --band:#1f1f1f; --band-sel:#1b2b44; --line:#333; --grid:#2a2a2a;
    --text-primary:#efefef; --text-secondary:#9c9c9c; --text-tertiary:#7a7a7a;
    --series-1:#338ced; --series-2:#e76624; --series-3:#00a888;
    --accent-bg:#17263b; --warn:#f0a050;
  }
}
:root[data-theme="dark"] .viz-root{
    color-scheme:dark;
    --surface-0:#111111; --surface-1:#191919; --surface-2:#222222;
    --band:#1f1f1f; --band-sel:#1b2b44; --line:#333; --grid:#2a2a2a;
    --text-primary:#efefef; --text-secondary:#9c9c9c; --text-tertiary:#7a7a7a;
    --series-1:#338ced; --series-2:#e76624; --series-3:#00a888;
    --accent-bg:#17263b; --warn:#f0a050;
}
*{box-sizing:border-box}
body{margin:0;background:var(--surface-0)}
.viz-root{font:14px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:var(--text-primary);background:var(--surface-0);min-height:100vh;padding:24px 28px 60px;max-width:1240px;margin:0 auto}
h1{font-size:22px;margin:0 0 2px;font-weight:650;letter-spacing:-.01em}
h2{font-size:16px;margin:0 0 10px;font-weight:620}
.sub{color:var(--text-secondary);font-size:13px}
.card{background:var(--surface-1);border:1px solid var(--line);border-radius:12px;padding:16px 18px;margin-top:16px}
.controls{display:flex;flex-wrap:wrap;gap:14px 22px;align-items:flex-end}
.ctl{display:flex;flex-direction:column;gap:4px}
.ctl label{font-size:12px;color:var(--text-secondary)}
.seg{display:inline-flex;border:1px solid var(--line);border-radius:8px;overflow:hidden}
.seg button{border:0;background:var(--surface-1);color:var(--text-primary);padding:6px 11px;font:inherit;font-size:13px;cursor:pointer}
.seg button+button{border-left:1px solid var(--line)}
.seg button.on{background:var(--accent-bg);color:var(--series-1);font-weight:600}
select,input[type=number]{font:inherit;font-size:13px;padding:5px 8px;border:1px solid var(--line);border-radius:8px;background:var(--surface-1);color:var(--text-primary)}
input[type=number]{width:72px}
.toggle{display:flex;align-items:center;gap:6px;font-size:13px;height:31px}
.kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin-top:16px}
.kpi{background:var(--surface-1);border:1px solid var(--line);border-radius:12px;padding:12px 14px}
.kpi .v{font-size:24px;font-weight:650;font-variant-numeric:tabular-nums}
.kpi .l{font-size:12px;color:var(--text-secondary)}
.chart-head{display:flex;justify-content:space-between;align-items:baseline;gap:12px;flex-wrap:wrap}
.legend{display:flex;gap:16px;font-size:12px;color:var(--text-secondary);align-items:center;flex-wrap:wrap}
.sw{display:inline-block;vertical-align:middle;margin-right:6px}
#chart svg{display:block;width:100%;height:auto;overflow:visible}
svg.sw{display:inline-block;vertical-align:middle;overflow:visible}
svg text{font-family:inherit}
.btn{border:1px solid var(--line);background:var(--surface-1);color:var(--text-primary);border-radius:8px;padding:5px 10px;font:inherit;font-size:12px;cursor:pointer}
.btn:hover{background:var(--surface-2)}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
th{font-size:12px;font-weight:600;color:var(--text-secondary);text-align:left;padding:6px 8px;border-bottom:1px solid var(--line);white-space:nowrap}
td{padding:7px 8px;border-bottom:1px solid var(--grid);vertical-align:middle}
td.n,th.n{text-align:right}
tr.click{cursor:pointer}
tr.click:hover td{background:var(--surface-2)}
tr.sel td{background:var(--accent-bg)}
.barcell{min-width:180px}
.bar{display:flex;align-items:center;gap:8px}
.bar .track{flex:1;height:12px;display:flex;gap:2px}
.bar .fill{height:12px;border-radius:0 4px 4px 0}
.bar .num{min-width:64px;text-align:right}
.muted{color:var(--text-tertiary)}
.pill{display:inline-block;font-size:11px;padding:1px 7px;border-radius:999px;background:var(--surface-2);color:var(--text-secondary);margin-left:6px;white-space:nowrap}
.pill.warn{color:var(--warn)}
.mons{display:flex;flex-wrap:wrap;gap:6px}
.mon{font-size:12px;background:var(--surface-2);border-radius:6px;padding:2px 7px;white-space:nowrap}
.mon b{font-weight:600}
tr.trainers>td{background:var(--surface-0);padding:6px 8px 10px 26px}
tr.trainers table td{border-bottom:1px dashed var(--grid);padding:5px 6px}
.tip{position:fixed;pointer-events:none;background:var(--surface-1);color:var(--text-primary);border:1px solid var(--line);border-radius:8px;padding:8px 10px;font-size:12px;box-shadow:0 4px 18px rgba(0,0,0,.12);z-index:10;display:none;max-width:280px}
.tip .t{font-weight:600;margin-bottom:3px}
.tip .r{display:flex;justify-content:space-between;gap:14px}
.tip .r span:first-child{color:var(--text-secondary)}
details summary{cursor:pointer;font-weight:600}
details{margin-top:4px}
.notes{font-size:13px;color:var(--text-secondary)}
.notes li{margin:3px 0}
code{font-size:12px;background:var(--surface-2);padding:1px 5px;border-radius:4px}
@media (max-width:760px){.kpis{grid-template-columns:repeat(2,1fr)}}
</style>
</head>
<body>
<div class="viz-root">
  <h1 id="title"></h1>
  <div class="sub" id="meta"></div>

  <div class="card controls" id="controls">
    <div class="ctl"><label>Player starter (sets rival teams)</label>
      <div class="seg" id="c-starter"></div></div>
    <div class="ctl"><label>Party size (exp split evenly)</label>
      <div class="seg" id="c-party"></div></div>
    <div class="ctl"><label>Growth rate</label><select id="c-growth"></select></div>
    <div class="ctl"><label>Start level</label><input type="number" id="c-start" min="1" max="50" value="5"></div>
    <div class="ctl"><label>Wild KOs per area</label><input type="number" id="c-wild" min="0" max="200" value="0"></div>
    <div class="ctl"><label>&nbsp;</label><label class="toggle"><input type="checkbox" id="c-sevii" checked> Sevii 1–3 story trip</label></div>
  </div>

  <div class="kpis" id="kpis"></div>

  <div class="card">
    <div class="chart-head">
      <h2 id="chart-title">Estimated party level vs. enemy levels</h2>
      <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
        <div class="legend">
          <span><svg class="sw" width="22" height="10"><line x1="1" y1="5" x2="21" y2="5" stroke="var(--series-1)" stroke-width="2.5"/></svg>Party level (est.)</span>
          <span><svg class="sw" width="10" height="10"><circle cx="5" cy="5" r="4" fill="var(--series-2)"/></svg>Average trainer ace in area</span>
          <span><svg class="sw" width="12" height="12"><rect x="2" y="2" width="8" height="8" transform="rotate(45 6 6)" fill="var(--series-2)" stroke="var(--surface-1)" stroke-width="1.5"/></svg>Gym leader / E4 ace</span>
          <span><svg class="sw" width="10" height="10"><rect x="2" y="1" width="6" height="9" fill="var(--series-1)"/></svg>Exp earned in area</span>
        </div>
        <button class="btn" id="zoom-btn" style="display:none"></button>
      </div>
    </div>
    <div id="chart"></div>
    <div class="sub" style="margin-top:4px">Hover a column for details. Click a shaded segment to open it below, then use the zoom button to see it route by route.</div>
  </div>

  <div class="card">
    <h2>Segments <span class="sub" style="font-weight:400">— each runs from a gym leader (included) up to the next leader (not included). Click a row to open it.</span></h2>
    <div style="overflow-x:auto"><table id="seg-table"></table></div>
  </div>

  <div class="card" id="detail"></div>

  <div class="card">
    <details>
      <summary>Model and assumptions</summary>
      <ul class="notes" id="notes"></ul>
    </details>
    <details>
      <summary id="excl-sum">Trainers not counted</summary>
      <div style="overflow-x:auto;margin-top:8px"><table id="excl-table"></table></div>
    </details>
  </div>
</div>
<div class="tip" id="tip"></div>

<script>
const DATA = __DATA__;
const NS = "http://www.w3.org/2000/svg";
const S = {starter: "BULBASAUR", party: 6, growth: "Medium Slow", start: 5, wild: 0, sevii: true, seg: 0, zoom: false, open: {}};

const fmt = n => Math.round(n).toLocaleString("en-US");
const esc = s => String(s).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const STARTERS = {BULBASAUR: "Bulbasaur", CHARMANDER: "Charmander", SQUIRTLE: "Squirtle"};

function active(tid) {
  const t = DATA.trainers[tid];
  return !t.variant || t.variant === DATA.rivalFor[S.starter];
}
function tName(t) {
  const base = t.name ? `${t.cls} ${t.name}` : t.cls;
  return base;
}
function levelOf(exp) {
  const tb = DATA.growth[S.growth];
  let L = 1;
  while (L < 100 && tb[L + 1] <= exp) L++;
  if (L >= 100) return 100;
  return L + (exp - tb[L]) / (tb[L + 1] - tb[L]);
}

function compute() {
  const tb = DATA.growth[S.growth];
  const startExp = tb[Math.max(1, Math.min(100, S.start))];
  let cum = 0;
  const areas = [], segs = [];
  DATA.segments.forEach((seg, si) => {
    const segStartCum = cum;
    const sa = [];
    seg.areas.forEach(a => {
      if (a.sevii && !S.sevii) return;
      const tr = a.trainers.filter(active).map(id => DATA.trainers[id]);
      const tExp = tr.reduce((s, t) => s + t.exp, 0);
      const wildAvg = a.wild.land ? a.wild.land.avg : (a.wild.water ? a.wild.water.avg : 0);
      const wExp = S.wild * wildAvg;
      const enemyMax = tr.length ? Math.max(...tr.flatMap(t => t.mons.map(m => m.lvl))) : null;
      // mean of each trainer's strongest mon: unlike enemyMax, it moves when any trainer's ace changes
      const enemyAvg = tr.length ? tr.reduce((s, t) => s + Math.max(...t.mons.map(m => m.lvl)), 0) / tr.length : null;
      const before = cum;
      cum += tExp + wExp;
      const rec = {a, seg, si, tr, tExp, wExp, exp: tExp + wExp, enemyMax, enemyAvg, wildAvg,
                   cumBefore: before, cumAfter: cum,
                   lvlBefore: levelOf(startExp + before / S.party), lvlAfter: levelOf(startExp + cum / S.party)};
      sa.push(rec); areas.push(rec);
    });
    const bossT = seg.boss.map(b => DATA.trainers[b]).filter(t => t && active(t.id))[0];
    const bossAce = bossT ? Math.max(...bossT.mons.map(m => m.lvl)) : null;
    const tExp = sa.reduce((s, r) => s + r.tExp, 0), wExp = sa.reduce((s, r) => s + r.wExp, 0);
    segs.push({seg, si, areas: sa, tExp, wExp, exp: tExp + wExp, cumStart: segStartCum, cumEnd: cum,
               lvlStart: levelOf(startExp + segStartCum / S.party), lvlEnd: levelOf(startExp + cum / S.party),
               boss: bossT, bossAce, nTrainers: sa.reduce((s, r) => s + r.tr.length, 0)});
  });
  return {areas, segs, startExp, total: cum};
}

/* ---------- tooltip ---------- */
const tip = document.getElementById("tip");
function showTip(ev, html) {
  tip.innerHTML = html; tip.style.display = "block";
  const pad = 14, w = tip.offsetWidth, h = tip.offsetHeight;
  let x = ev.clientX + pad, y = ev.clientY + pad;
  if (x + w > innerWidth - 8) x = ev.clientX - w - pad;
  if (y + h > innerHeight - 8) y = ev.clientY - h - pad;
  tip.style.left = x + "px"; tip.style.top = y + "px";
}
const hideTip = () => tip.style.display = "none";
const row = (k, v) => `<div class="r"><span>${k}</span><span>${v}</span></div>`;

/* ---------- main chart ---------- */
function el(tag, attrs, parent) {
  const e = document.createElementNS(NS, tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  if (parent) parent.appendChild(e);
  return e;
}
function drawChart(M) {
  const host = document.getElementById("chart");
  host.innerHTML = "";
  const zoom = S.zoom;
  const list = zoom ? M.segs[S.seg].areas : M.areas;
  const xpH = 56;  // exp bar strip between the level plot and the x labels
  const W = 1000, H = (zoom ? 430 : 400) + xpH;
  const m = {l: 44, r: 18, t: 34, b: (zoom ? 110 : 46) + xpH};
  const iw = W - m.l - m.r, ih = H - m.t - m.b;
  const n = list.length, bw = iw / n;
  const xs = i => m.l + i * bw;
  let yMax = 0, yMin = 100;
  list.forEach(r => { yMax = Math.max(yMax, r.lvlAfter, r.enemyMax || 0); yMin = Math.min(yMin, r.lvlBefore, r.enemyAvg || 100); });
  const lo = zoom ? Math.max(0, Math.floor((yMin - 3) / 5) * 5) : 0;
  const hi = Math.ceil((yMax + 3) / 10) * 10;
  const y = v => m.t + ih - (v - lo) / (hi - lo) * ih;
  const svg = el("svg", {viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Party level and enemy level by area"}, host);

  // segment bands
  const groups = [];
  list.forEach((r, i) => {
    const g = groups[groups.length - 1];
    if (g && g.si === r.si) g.end = i; else groups.push({si: r.si, start: i, end: i});
  });
  groups.forEach((g, k) => {
    const x0 = xs(g.start), x1 = xs(g.end + 1);
    const sel = g.si === S.seg && !zoom;
    const band = el("rect", {x: x0, y: m.t, width: x1 - x0, height: ih + xpH,
      fill: sel ? "var(--band-sel)" : (k % 2 ? "var(--surface-1)" : "var(--band)")}, svg);
    if (!zoom) {
      band.style.cursor = "pointer";
      const seg = M.segs[g.si];
      const lbl = el("text", {x: (x0 + x1) / 2, y: m.t - 10, "text-anchor": "middle", "font-size": 12, "font-weight": 600,
        fill: sel ? "var(--series-1)" : "var(--text-secondary)"}, svg);
      lbl.textContent = seg.seg.id;
      const bl = el("text", {x: (x0 + x1) / 2, y: H - m.b + xpH + 18, "text-anchor": "middle", "font-size": 11, fill: "var(--text-secondary)"}, svg);
      const nextBoss = seg.boss ? (seg.seg.final ? "Champion" : seg.boss.name) : "";
      bl.textContent = (x1 - x0) > 50 ? `→ ${nextBoss}` : "";
      const bl2 = el("text", {x: (x0 + x1) / 2, y: H - m.b + xpH + 33, "text-anchor": "middle", "font-size": 11, fill: "var(--text-tertiary)"}, svg);
      bl2.textContent = (x1 - x0) > 50 ? `+${fmt(Math.round(seg.exp / 1000))}k exp` : "";
    }
  });

  // grid
  for (let v = lo; v <= hi; v += (hi - lo) > 40 ? 10 : 5) {
    el("line", {x1: m.l, x2: W - m.r, y1: y(v), y2: y(v), stroke: "var(--grid)", "stroke-width": 1}, svg);
    const t = el("text", {x: m.l - 8, y: y(v) + 4, "text-anchor": "end", "font-size": 11, fill: "var(--text-tertiary)"}, svg);
    t.textContent = v;
  }
  const yl = el("text", {x: 12, y: m.t + ih / 2, "font-size": 11, fill: "var(--text-tertiary)", transform: `rotate(-90 12 ${m.t + ih / 2})`, "text-anchor": "middle"}, svg);
  yl.textContent = "Level";

  // area labels in zoom
  if (zoom) list.forEach((r, i) => {
    const cx = xs(i) + bw / 2, ty = m.t + ih + xpH + 12;
    const t = el("text", {x: cx, y: ty, "text-anchor": "end", "font-size": 11, fill: "var(--text-secondary)",
      transform: `rotate(-35 ${cx} ${ty})`}, svg);
    t.textContent = r.a.name.length > 26 ? r.a.name.slice(0, 25) + "…" : r.a.name;
  });

  // exp bars, scaled to the largest area in view
  const xpBase = m.t + ih + xpH, xpMax = Math.max(1, ...list.map(r => r.exp)), barW = Math.min(28, bw * 0.6);
  el("line", {x1: m.l, x2: W - m.r, y1: xpBase, y2: xpBase, stroke: "var(--grid)", "stroke-width": 1}, svg);
  const xl = el("text", {x: m.l - 8, y: xpBase - 2, "text-anchor": "end", "font-size": 11, fill: "var(--text-tertiary)"}, svg);
  xl.textContent = "Exp";
  list.forEach((r, i) => {
    if (!r.exp) return;
    const cx = xs(i) + bw / 2, h = v => v / xpMax * (xpH - 22);
    const tH = h(r.tExp), wH = h(r.wExp);
    el("rect", {x: cx - barW / 2, y: xpBase - tH, width: barW, height: tH, fill: "var(--series-1)"}, svg);
    if (wH) el("rect", {x: cx - barW / 2, y: xpBase - tH - wH, width: barW, height: wH, fill: "var(--series-3)"}, svg);
    if (zoom) {
      const t = el("text", {x: cx, y: xpBase - tH - wH - 4, "text-anchor": "middle", "font-size": 11, fill: "var(--text-secondary)"}, svg);
      t.textContent = fmt(r.exp);
    }
  });

  // party level line
  const pts = [[xs(0), y(list[0].lvlBefore)]].concat(list.map((r, i) => [xs(i + 1), y(r.lvlAfter)]));
  el("polyline", {points: pts.map(p => p.join(",")).join(" "), fill: "none", stroke: "var(--series-1)", "stroke-width": 2.5, "stroke-linejoin": "round"}, svg);

  // enemy markers
  list.forEach((r, i) => {
    if (r.enemyMax == null) return;
    const boss = r.a.kind === "leader" || r.a.kind === "elite";
    const cx = xs(i) + bw / 2, cy = y(boss ? r.enemyMax : r.enemyAvg);
    if (boss) {
      const s = 6.5;
      el("rect", {x: cx - s, y: cy - s, width: 2 * s, height: 2 * s, transform: `rotate(45 ${cx} ${cy})`,
        fill: "var(--series-2)", stroke: "var(--surface-1)", "stroke-width": 2}, svg);
      if (r.a.kind === "leader" || zoom) {
        const t = el("text", {x: cx, y: cy - 12, "text-anchor": "middle", "font-size": 11, "font-weight": 600, fill: "var(--text-primary)"}, svg);
        t.textContent = (r.a.kind === "leader" || !zoom) ? `${r.a.name.split(" ")[0]} ${r.enemyMax}` : `${r.enemyMax}`;
      }
    } else {
      if (zoom) {
        const t = el("text", {x: cx, y: cy + 18, "text-anchor": "middle", "font-size": 11, "font-weight": 600, fill: "var(--text-primary)"}, svg);
        t.textContent = r.enemyAvg.toFixed(1);
      }
      el("circle", {cx, cy, r: Math.min(4.5, Math.max(3, bw / 3)), fill: "var(--series-2)", stroke: "var(--surface-1)", "stroke-width": 1.5}, svg);
    }
  });

  // end label for line
  const last = list[list.length - 1];
  const et = el("text", {x: xs(n) - 4, y: y(last.lvlAfter) + 16, "text-anchor": "end", "font-size": 12, "font-weight": 600, fill: "var(--series-1)"}, svg);
  et.textContent = `Lv ${last.lvlAfter.toFixed(1)}`;

  // hover layer
  const cross = el("line", {y1: m.t, y2: xpBase, stroke: "var(--text-tertiary)", "stroke-width": 1, "stroke-dasharray": "3 3", visibility: "hidden"}, svg);
  list.forEach((r, i) => {
    const hit = el("rect", {x: xs(i), y: m.t, width: bw, height: ih + xpH, fill: "transparent"}, svg);
    hit.style.cursor = "pointer";
    hit.addEventListener("mousemove", ev => {
      cross.setAttribute("x1", xs(i) + bw / 2); cross.setAttribute("x2", xs(i) + bw / 2); cross.setAttribute("visibility", "visible");
      showTip(ev, `<div class="t">${esc(r.a.name)}</div><div class="muted" style="margin-bottom:4px">Segment ${r.seg.id} · ${esc(r.seg.name)}</div>` +
        row("Trainers", r.tr.length) + row("Trainer exp", fmt(r.tExp)) + (r.wExp ? row("Wild exp", fmt(r.wExp)) : "") +
        row("Cumulative exp", fmt(r.cumAfter)) + row("Party Lv", `${r.lvlBefore.toFixed(1)} → ${r.lvlAfter.toFixed(1)}`) +
        row("Average trainer ace Lv", r.enemyAvg == null ? "—" : r.enemyAvg.toFixed(1)) +
        row("Highest enemy Lv", r.enemyMax ?? "—") +
        (r.a.wild.land ? row("Wild (land)", `Lv ${r.a.wild.land.min}–${r.a.wild.land.max} · ${fmt(r.a.wild.land.avg)}/KO`) : "") +
        (r.a.wild.water ? row("Wild (surf)", `Lv ${r.a.wild.water.min}–${r.a.wild.water.max} · ${fmt(r.a.wild.water.avg)}/KO`) : ""));
    });
    hit.addEventListener("mouseleave", () => { hideTip(); cross.setAttribute("visibility", "hidden"); });
    hit.addEventListener("click", () => { S.seg = r.si; S.open[r.a.name] = true; render(); document.getElementById("detail").scrollIntoView({behavior: "smooth", block: "start"}); });
  });

  const zb = document.getElementById("zoom-btn");
  zb.style.display = "inline-block";
  zb.textContent = zoom ? "← Show all segments" : `Zoom to segment ${M.segs[S.seg].seg.id}`;
  document.getElementById("chart-title").textContent = zoom
    ? `Segment ${M.segs[S.seg].seg.id} · ${M.segs[S.seg].seg.name} — by area`
    : "Estimated party level vs. enemy levels";
}

/* ---------- segment table ---------- */
function barCell(t, w, max) {
  const pt = max ? t / max * 100 : 0, pw = max ? w / max * 100 : 0;
  return `<div class="bar"><div class="track">${t ? `<div class="fill" style="width:${pt}%;background:var(--series-1)"></div>` : ""}${w ? `<div class="fill" style="width:${pw}%;background:var(--series-3)"></div>` : ""}</div><span class="num">${fmt(t + w)}</span></div>`;
}
function drawSegTable(M) {
  const max = Math.max(...M.segs.map(s => s.exp));
  const wildOn = S.wild > 0;
  let h = `<tr><th>Seg</th><th>Span</th><th class="n">Trainers</th><th class="barcell">Exp in segment${wildOn ? ' <span class="muted">(<span style="color:var(--series-1)">■</span> trainers <span style="color:var(--series-3)">■</span> wild)</span>' : ""}</th>
    <th class="n">Cumulative</th><th class="n">Party Lv</th><th class="n">Gain</th><th>Ends at</th><th class="n">Ace Lv</th><th class="n">Ace − party</th></tr>`;
  M.segs.forEach((s, i) => {
    const gap = s.bossAce != null ? s.bossAce - s.lvlEnd : null;
    const bossLabel = s.boss ? (s.seg.final ? "end of game" : `${esc(s.boss.name)}`) : "—";
    h += `<tr class="click ${i === S.seg ? "sel" : ""}" data-i="${i}"><td><b>${s.seg.id}</b></td><td>${esc(s.seg.name)}</td>
      <td class="n">${s.nTrainers}</td><td class="barcell">${barCell(s.tExp, s.wExp, max)}</td>
      <td class="n">${fmt(s.cumEnd)}</td><td class="n">${s.lvlStart.toFixed(1)} → ${s.lvlEnd.toFixed(1)}</td>
      <td class="n"><b>+${(s.lvlEnd - s.lvlStart).toFixed(1)}</b></td><td>${bossLabel}</td>
      <td class="n">${s.bossAce ?? "—"}</td><td class="n">${s.seg.final ? '<span class="muted">—</span>' : (gap == null ? "—" : (gap > 0 ? "+" : "") + gap.toFixed(1))}</td></tr>`;
  });
  const T = document.getElementById("seg-table");
  T.innerHTML = h;
  T.querySelectorAll("tr.click").forEach(tr => tr.addEventListener("click", () => { S.seg = +tr.dataset.i; render(); }));
}

/* ---------- detail ---------- */
function median(a) { const b = [...a].sort((x, y) => x - y); return b.length ? b[Math.floor(b.length / 2)] : 0; }
function drawDetail(M) {
  const s = M.segs[S.seg];
  const max = Math.max(1, ...s.areas.map(r => r.exp));
  let h = `<div class="chart-head"><h2>Segment ${s.seg.id} · ${esc(s.seg.name)}</h2>
    <div class="sub">${fmt(s.exp)} exp · ${s.nTrainers} trainers · party Lv ${s.lvlStart.toFixed(1)} → ${s.lvlEnd.toFixed(1)}${s.bossAce != null && !s.seg.final ? ` · next: ${esc(s.boss.name)}, ace Lv ${s.bossAce}` : ""}</div></div>
    <div style="overflow-x:auto"><table><tr><th>Area</th><th class="n">Trainers</th><th class="barcell">Exp${S.wild ? " (trainers + wild)" : ""}</th><th class="n">% of seg</th>
    <th class="n">Party Lv after</th><th class="n">Avg ace Lv</th><th class="n">Max enemy Lv</th><th>Wild (land / surf)</th><th class="n" title="Wild KOs that equal this area's trainer exp">Wild KOs ≈ trainers</th></tr>`;
  s.areas.forEach(r => {
    const key = r.a.name, open = !!S.open[key];
    const w = r.a.wild;
    const wildTxt = [w.land ? `Lv ${w.land.min}–${w.land.max} · ${fmt(w.land.avg)}/KO` : "", w.water ? `<span class="muted">surf Lv ${w.water.min}–${w.water.max} · ${fmt(w.water.avg)}/KO</span>` : ""].filter(Boolean).join("<br>") || '<span class="muted">—</span>';
    const equiv = r.wildAvg && r.tExp ? fmt(r.tExp / r.wildAvg) : '<span class="muted">—</span>';
    const tag = r.a.kind === "leader" ? '<span class="pill">leader</span>' : r.a.kind === "elite" ? '<span class="pill">Elite Four</span>' : r.a.sevii ? '<span class="pill">Sevii</span>' : "";
    h += `<tr class="click" data-k="${esc(key)}"><td>${r.tr.length ? (open ? "▾ " : "▸ ") : '<span class="muted">· </span>'}${esc(r.a.name)}${tag}</td>
      <td class="n">${r.tr.length || '<span class="muted">0</span>'}</td><td class="barcell">${barCell(r.tExp, r.wExp, max)}</td>
      <td class="n">${s.exp ? (r.exp / s.exp * 100).toFixed(0) + "%" : "—"}</td>
      <td class="n">${r.lvlAfter.toFixed(1)}</td><td class="n">${r.enemyAvg == null ? '<span class="muted">—</span>' : r.enemyAvg.toFixed(1)}</td><td class="n">${r.enemyMax ?? '<span class="muted">—</span>'}</td>
      <td style="font-size:12px">${wildTxt}</td><td class="n">${equiv}</td></tr>`;
    if (open && r.tr.length) {
      const med = median(r.tr.map(t => Math.max(...t.mons.map(m => m.lvl))));
      h += `<tr class="trainers"><td colspan="9"><table>`;
      [...r.tr].sort((a, b) => b.exp - a.exp).forEach(t => {
        const tmax = Math.max(...t.mons.map(m => m.lvl));
        const flags = (t.double ? '<span class="pill">double</span>' : "") + (t.variant ? `<span class="pill">rival: ${STARTERS[t.variant]}</span>` : "") +
          (r.tr.length > 2 && tmax - med >= 6 ? `<span class="pill warn" title="Ace is ${tmax - med} levels above this area's median trainer">⚑ +${tmax - med} vs area</span>` : "");
        h += `<tr><td style="width:250px">${esc(tName(t))}${flags}<div class="muted" style="font-size:11px">${t.id}</div></td>
          <td><div class="mons">${t.mons.map(m => `<span class="mon">${esc(m.sp)} <b>Lv${m.lvl}</b> <span class="muted">· ${fmt(m.exp)}</span></span>`).join("")}</div></td>
          <td class="n" style="width:90px"><b>${fmt(t.exp)}</b></td></tr>`;
      });
      h += `</table></td></tr>`;
    }
  });
  h += `</table></div>`;
  const D = document.getElementById("detail");
  D.innerHTML = h;
  D.querySelectorAll("tr.click").forEach(tr => tr.addEventListener("click", () => { const k = tr.dataset.k; S.open[k] = !S.open[k]; drawDetail(M); }));
}

function drawKpis(M) {
  const end = M.segs[M.segs.length - 1];
  const champ = end.bossAce;
  const tCount = M.segs.reduce((a, s) => a + s.nTrainers, 0);
  const items = [
    [fmt(M.total), "Total exp, start → Champion"],
    [tCount, "Trainer battles counted"],
    [`Lv ${M.segs[0].lvlStart.toFixed(0)} → ${end.lvlEnd.toFixed(1)}`, `${S.party}-mon party, ${S.growth}`],
    [champ != null ? `${(champ - M.segs[M.segs.length - 1].areas.slice(-1)[0].lvlBefore).toFixed(1)}` : "—", "Champion ace Lv − party Lv at the fight"],
  ];
  document.getElementById("kpis").innerHTML = items.map(([v, l]) => `<div class="kpi"><div class="v">${v}</div><div class="l">${l}</div></div>`).join("");
}

function drawExcluded() {
  const ex = DATA.excluded;
  document.getElementById("excl-sum").textContent = `Trainers not counted (${ex.length})`;
  let h = `<tr><th>Trainer</th><th>Map</th><th>Reason</th><th class="n">Exp</th></tr>`;
  ex.forEach(t => {
    h += `<tr><td>${esc(tName(t))} <span class="muted" style="font-size:11px">${t.id}</span></td><td>${esc(t.maps.join(", "))}</td>
      <td${t.reason.startsWith("UNASSIGNED") ? ' style="color:var(--warn);font-weight:600"' : ""}>${esc(t.reason)}</td><td class="n">${fmt(t.exp)}</td></tr>`;
  });
  document.getElementById("excl-table").innerHTML = h;
}

function drawNotes() {
  const m = DATA.meta;
  document.getElementById("notes").innerHTML = [
    `Source: <code>${esc(m.repo)}</code> @ <code>${esc(m.branch || "?")}</code> <code>${esc((m.commit || "").slice(0, 10))}</code>${m.dirty ? " (uncommitted changes)" : ""}, generated ${esc(m.generated)}.`,
    `Exp per KO mirrors <code>getexp</code> in <code>src/battle_script_commands.c</code>: <code>expYield × level / 7</code>, then <code>× 150 / 100</code> in trainer battles. No Lucky Egg, traded-mon bonus or Exp. Share.`,
    `Party model: all exp goes into one pool, split evenly across N party members who start at the start level. That's exact (up to rounding) when the party rotates evenly. A single carry gets more levels than shown.`,
    `Rival and Champion teams depend on your starter: Bulbasaur → rival Charmander, Charmander → rival Squirtle, Squirtle → rival Bulbasaur.`,
    `Wild exp uses FireRed encounter tables: average of <code>expYield × level / 7</code> over slots, weighted by slot rate, with levels uniform across each slot's range. Areas with several floors average the floors equally. Wild exp only adds to totals when “Wild KOs per area” is above 0 (it uses land, or surf where there's no land table).`,
    `Lass Crissy (Route 4) and PokéManiac Mark (Route 10) stand on water-locked tiles, so they're counted right after Koga (Surf needs his badge).`,
    `Order follows the usual route: Surge before Erika, Koga before Sabrina. Both Fuchsia approaches (Routes 12–15 and 16–18) count in segment 04. Rematches and postgame (Sevii 4–7, Mt. Ember Rockets, E4/Champion rematch) aren't counted.`,
    `Fractional levels show progress toward the next level (Lv 23.5 = halfway from 23 to 24).`,
  ].map(x => `<li>${x}</li>`).join("");
}

function buildControls() {
  const st = document.getElementById("c-starter");
  st.innerHTML = Object.keys(STARTERS).map(k => `<button data-v="${k}">${STARTERS[k]}</button>`).join("");
  const pt = document.getElementById("c-party");
  pt.innerHTML = [1, 2, 3, 4, 5, 6].map(k => `<button data-v="${k}">${k}</button>`).join("");
  const gr = document.getElementById("c-growth");
  gr.innerHTML = Object.keys(DATA.growth).map(k => `<option>${k}</option>`).join("");
  gr.value = S.growth;
  st.addEventListener("click", e => { if (e.target.dataset.v) { S.starter = e.target.dataset.v; render(); } });
  pt.addEventListener("click", e => { if (e.target.dataset.v) { S.party = +e.target.dataset.v; render(); } });
  gr.addEventListener("change", () => { S.growth = gr.value; render(); });
  document.getElementById("c-start").addEventListener("input", e => { S.start = Math.max(1, Math.min(60, +e.target.value || 1)); render(); });
  document.getElementById("c-wild").addEventListener("input", e => { S.wild = Math.max(0, +e.target.value || 0); render(); });
  document.getElementById("c-sevii").addEventListener("change", e => { S.sevii = e.target.checked; render(); });
  document.getElementById("zoom-btn").addEventListener("click", () => { S.zoom = !S.zoom; render(); });
}
function syncControls() {
  document.querySelectorAll("#c-starter button").forEach(b => b.classList.toggle("on", b.dataset.v === S.starter));
  document.querySelectorAll("#c-party button").forEach(b => b.classList.toggle("on", +b.dataset.v === S.party));
}

function render() {
  syncControls();
  const M = compute();
  drawKpis(M); drawChart(M); drawSegTable(M); drawDetail(M);
}

document.getElementById("title").textContent = DATA.meta.title;
document.getElementById("meta").textContent = `${DATA.meta.repo} · ${DATA.meta.branch || ""} ${(DATA.meta.commit || "").slice(0, 10)} · generated ${DATA.meta.generated}`;
buildControls(); drawNotes(); drawExcluded(); render();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main()
