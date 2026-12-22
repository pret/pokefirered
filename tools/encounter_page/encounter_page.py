#!/usr/bin/env python3
"""Build a self-contained HTML page of every map's wild encounter table.

Reads, relative to the pokefirered repo root:
  src/data/wild_encounters.json      encounter tables + slot rates
  include/constants/species.h         species numbers (used for Kanto/Johto/Hoenn tags)
  src/data/text/species_names.h       in-game species names

Usage:
  python3 tools/encounter_page.py                       # repo = cwd, writes ./encounter_tables.html
  python3 tools/encounter_page.py --repo ~/repos/pokefirered -o /tmp/enc.html
  python3 tools/encounter_page.py --static -o share.html   # no-JS version for sharing
"""
import argparse
import datetime
import html as html_lib
import json
import re
import subprocess
import sys
from pathlib import Path

ENCOUNTERS = "src/data/wild_encounters.json"
SPECIES_H = "include/constants/species.h"
NAMES_H = "src/data/text/species_names.h"

# Display label per encounter method; fishing is split per rod using the JSON's "groups".
METHOD_LABELS = {
    "land_mons": "Grass / cave",
    "water_mons": "Surfing",
    "rock_smash_mons": "Rock Smash",
    "old_rod": "Old Rod",
    "good_rod": "Good Rod",
    "super_rod": "Super Rod",
}
SEVII = ("OneIsland", "TwoIsland", "ThreeIsland", "FourIsland",
         "FiveIsland", "SixIsland", "SevenIsland")
CATEGORY_ORDER = ["Routes", "Caves & dungeons", "Towns & cities", "Safari Zone", "Sevii Islands"]


def parse_args():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--repo", type=Path, default=Path("."),
                   help="path to the pokefirered repo root (default: current directory)")
    p.add_argument("-o", "--output", type=Path, default=Path("encounter_tables.html"),
                   help="output HTML path (default: ./encounter_tables.html)")
    p.add_argument("--label", default=None,
                   help="source label shown on the page (default: git branch @ short hash)")
    p.add_argument("--static", action="store_true",
                   help="pre-render every table into the HTML with no JavaScript "
                        "(for sharing / viewers that don't run JS); drops search and filters")
    return p.parse_args()


def git_label(repo):
    try:
        branch = subprocess.run(["git", "-C", str(repo), "rev-parse", "--abbrev-ref", "HEAD"],
                                capture_output=True, text=True, check=True).stdout.strip()
        commit = subprocess.run(["git", "-C", str(repo), "rev-parse", "--short", "HEAD"],
                                capture_output=True, text=True, check=True).stdout.strip()
        dirty = subprocess.run(["git", "-C", str(repo), "status", "--porcelain", "--", ENCOUNTERS],
                               capture_output=True, text=True, check=True).stdout.strip()
        return f"{branch} @ {commit}" + (" (uncommitted encounter edits)" if dirty else "")
    except (OSError, subprocess.CalledProcessError):
        return "unknown revision"


def load_species(repo):
    """Return {SPECIES_CONST: (display_name, generation_tag)}."""
    numbers = {}
    for line in (repo / SPECIES_H).read_text().splitlines():
        m = re.match(r"#define\s+(SPECIES_\w+)\s+(\d+)\b", line)
        if m:
            numbers[m.group(1)] = int(m.group(2))

    names = {}
    names_path = repo / NAMES_H
    if names_path.exists():
        for m in re.finditer(r'\[(SPECIES_\w+)\]\s*=\s*_\("([^"]*)"\)', names_path.read_text()):
            names[m.group(1)] = m.group(2)

    def pretty(raw):
        # "FARFETCH'D" -> "Farfetch'd", "HO-OH" -> "Ho-Oh", "MR. MIME" -> "Mr. Mime"
        return re.sub(r"[^\s-]+", lambda w: w.group(0)[0].upper() + w.group(0)[1:].lower(), raw)

    def gen(num):
        if 1 <= num <= 151:
            return "K"
        if 152 <= num <= 251:
            return "J"
        if 277 <= num <= 411:
            return "H"
        return ""

    out = {}
    for const, num in numbers.items():
        raw = names.get(const) or const.removeprefix("SPECIES_").replace("_", " ")
        out[const] = (pretty(raw), gen(num))
    return out


def map_display_name(base_label):
    # "sMtMoonB1F_FireRed" -> "Mt. Moon B1F"; "sSixIslandAlteringCave_2_FireRed" -> "... (2)"
    stem = base_label[1:].rsplit("_", 1)[0]
    stem, _, variant = stem.partition("_")
    tokens = re.findall(r"B?\d+F|\d+|[A-Z][a-z]+|[A-Z]+(?=[A-Z][a-z]|\d|$)", stem)
    name = " ".join(tokens).replace("Pokemon", "Pokémon").replace("Mt ", "Mt. ").replace("Digletts", "Diglett's")
    return f"{name} ({variant})" if variant else name


def map_category(base_label):
    stem = base_label[1:]
    if stem.startswith("Route"):
        return "Routes"
    if stem.startswith(SEVII):
        return "Sevii Islands"
    if stem.startswith("SafariZone"):
        return "Safari Zone"
    if re.match(r"\w+(City|Town)_", stem):
        return "Towns & cities"
    return "Caves & dungeons"


def natural_key(text):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", text)]


def build_data(repo, label):
    raw = json.loads((repo / ENCOUNTERS).read_text())
    group = next(g for g in raw["wild_encounter_groups"] if g.get("for_maps"))
    fields = {f["type"]: f for f in group["fields"]}
    species_info = load_species(repo)

    species_index, species_list = {}, []

    def sidx(const):
        if const not in species_index:
            name, gen = species_info.get(const, (const, ""))
            species_index[const] = len(species_list)
            species_list.append([name, gen])
        return species_index[const]

    def aggregate(mons, rates, slots):
        total = sum(rates[i] for i in slots)
        agg = {}
        for i in slots:
            mon = mons[i]
            row = agg.setdefault(mon["species"], [mon["min_level"], mon["max_level"], 0.0])
            row[0] = min(row[0], mon["min_level"])
            row[1] = max(row[1], mon["max_level"])
            row[2] += rates[i] * 100.0 / total
        rows = [[sidx(sp), lo, hi, round(pct, 1)] for sp, (lo, hi, pct) in agg.items()]
        rows.sort(key=lambda r: -r[3])
        return rows

    maps = []
    for enc in group["encounters"]:
        label_ = enc["base_label"]
        version = label_.rsplit("_", 1)[-1]
        methods = []
        for ftype in ("land_mons", "water_mons", "rock_smash_mons", "fishing_mons"):
            if ftype not in enc:
                continue
            mons = enc[ftype]["mons"]
            rates = fields[ftype]["encounter_rates"]
            groups = fields[ftype].get("groups") or {ftype: list(range(len(rates)))}
            for gname, slots in groups.items():
                methods.append({
                    "l": METHOD_LABELS.get(gname, gname),
                    "k": gname,
                    "r": enc[ftype]["encounter_rate"],
                    "rows": aggregate(mons, rates, slots),
                })
        cat = map_category(label_)
        name = map_display_name(label_)
        maps.append({"n": name, "c": cat, "v": version, "m": methods,
                     "o": [CATEGORY_ORDER.index(cat)] + natural_key(name)})
    maps.sort(key=lambda m: (m["v"], m["o"]))
    for m in maps:
        del m["o"]

    return {
        "meta": {
            "source": label,
            "generated": datetime.date.today().isoformat(),
            "categories": CATEGORY_ORDER,
            "versions": sorted({m["v"] for m in maps}),
        },
        "species": species_list,
        "maps": maps,
    }


def main():
    args = parse_args()
    repo = args.repo.expanduser().resolve()
    if not (repo / ENCOUNTERS).exists():
        sys.exit(f"error: {repo / ENCOUNTERS} not found; pass --repo <pokefirered root>")
    data = build_data(repo, args.label or git_label(repo))
    html = render_static(data) if args.static else render_dynamic(data)
    out = args.output.expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    print(f"wrote {out} ({len(data['maps'])} tables, {len(data['species'])} species)")


def render_dynamic(data):
    """JS-rendered page: data embedded as JSON, cards drawn in the browser."""
    payload = json.dumps(data, separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/")
    return TEMPLATE.replace("__DATA__", payload)


def render_static(data):
    """Pre-rendered page: same markup the JS would draw, no script, all versions in order."""
    esc = html_lib.escape
    species = data["species"]
    meta = data["meta"]

    def slug(*parts):
        return "-".join(re.sub(r"[^a-z0-9]+", "-", p.lower()).strip("-") for p in parts)

    def species_of(maps):
        return {r[0] for m in maps for x in m["m"] for r in x["rows"]}

    def card(m):
        sp = species_of([m])
        j = sum(species[i][1] == "J" for i in sp)
        h = sum(species[i][1] == "H" for i in sp)
        sub = f"{len(sp)} species" + (f" · {j} Johto" if j else "") + (f" · {h} Hoenn" if h else "")
        blocks = []
        for x in m["m"]:
            rows = []
            for si, lo, hi, pct in x["rows"]:
                name, gen = species[si]
                lv = f"Lv {lo}" if lo == hi else f"Lv {lo}–{hi}"
                rows.append(f'<tr><td><i class="g {esc(gen)}"></i>{esc(name)}</td><td class="lv">{lv}</td>'
                            f'<td class="pc"><div class="bar"><span style="width:{min(100, pct)}%"></span>'
                            f'<em>{pct:g}%</em></div></td></tr>')
            blocks.append(f'<div class="mh"><span>{esc(x["l"])}</span><span>rate {x["r"]}</span></div>'
                          f'<table><tbody>{"".join(rows)}</tbody></table>')
        return f'<article><h3>{esc(m["n"])}</h3><div class="sub">{esc(sub)}</div>{"".join(blocks)}</article>'

    nav, body = [], []
    for v in meta["versions"]:
        vmaps = [m for m in data["maps"] if m["v"] == v]
        sp = species_of(vmaps)
        stats = "".join(f"<div><b>{n}</b>{label}</div>" for n, label in (
            (len(vmaps), "tables"), (len(sp), "distinct species"),
            (sum(species[i][1] == "J" for i in sp), "Johto species"),
            (sum(species[i][1] == "H" for i in sp), "Hoenn species")))
        links = []
        body.append(f'<h2 class="ver" id="{slug(v)}">{esc(v)}</h2><div class="stats">{stats}</div>')
        for c in meta["categories"]:
            cmaps = [m for m in vmaps if m["c"] == c]
            if not cmaps:
                continue
            links.append(f'<a href="#{slug(v, c)}">{esc(c)}</a>')
            body.append(f'<section id="{slug(v, c)}"><h2>{esc(c)}</h2>'
                        f'<div class="grid">{"".join(card(m) for m in cmaps)}</div></section>')
        nav.append(f'<p><a href="#{slug(v)}"><b>{esc(v)}</b></a> {" · ".join(links)}</p>')

    page = TEMPLATE
    page = page.replace('<p id="src"></p>',
                        f'<p id="src">Source: {esc(meta["source"])} · generated {esc(meta["generated"])}</p>')
    page = re.sub(r"<!--controls-->.*?<!--/controls-->", f'<nav class="vnav">{"".join(nav)}</nav>', page, flags=re.S)
    page = page.replace('<main class="wrap" id="list"></main>', f'<main class="wrap" id="list">{"".join(body)}</main>')
    page = re.sub(r"<!--script-->.*?<!--/script-->", "", page, flags=re.S)
    return page


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Wild encounter tables</title>
<meta name="claude:search" content="A browsable reference of every map's wild Pokémon encounter table in a FireRed/LeafGreen decomp mod. Pick a game version, filter by area type, or search a map or species to see each Pokémon's level range and encounter chance by method. Cards per map with chance bars and Kanto, Johto and Hoenn tags, like a field guide or Pokédex habitat list.">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@600;700&family=Inter:wght@400;500;600&display=swap" rel="stylesheet">
<style>
:root{color-scheme:light dark;--bg:light-dark(#ffffff,#121417);--ink:light-dark(#15171c,#eceef2);--mute:light-dark(#5c6270,#9aa1ad);--line:light-dark(#e4e6ea,#2a2e35);--card:light-dark(#ffffff,#181b20);--red:#cf3a2c;--redink:#fff;--kanto:light-dark(#cf3a2c,#ff7a6b);--johto:light-dark(#a87e00,#e6bf3a);--hoenn:light-dark(#2a63b8,#6fa3f0);--bar:light-dark(#f2d6d2,#4a2421)}
:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}
*{box-sizing:border-box;min-width:0}
html{scroll-padding-top:16px}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 Inter,system-ui,sans-serif;overflow-x:clip}
h1,h2,h3{font-family:"Space Grotesk",Inter,sans-serif;line-height:1.05;margin:0}
.wrap{max-width:1240px;margin:0 auto;padding-inline:max(16px,4vw)}
@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}}
</style>
</head>
<body>
<style>
header{background:var(--red);color:var(--redink);padding-block:clamp(24px,4vw,48px)}
header h1{font-size:clamp(32px,5vw,52px)}
header p{margin:8px 0 0;opacity:.9;font-size:15px}
.stats{display:flex;flex-wrap:wrap;gap:12px 40px;margin-top:24px}
.stats div{font-size:14px}.stats b{display:block;font:700 clamp(28px,4vw,40px)/1 "Space Grotesk",sans-serif}
.controls{display:flex;flex-wrap:wrap;gap:12px;align-items:center;padding-block:20px;border-bottom:1px solid var(--line)}
.seg{display:flex;border:1px solid var(--line);border-radius:10px;overflow:hidden}
.seg button,.chips button{font:600 15px Inter,sans-serif;min-height:44px;padding:0 16px;border:0;background:transparent;color:var(--ink);cursor:pointer}
.seg button[aria-pressed=true]{background:var(--ink);color:var(--bg)}
#q{flex:1 1 240px;font:16px Inter,sans-serif;min-height:44px;padding:0 14px;border:1px solid var(--line);border-radius:10px;background:var(--card);color:var(--ink)}
.chips{display:flex;flex-wrap:wrap;gap:8px;width:100%}
.chips button{border:1px solid var(--line);border-radius:999px;min-height:40px;font-weight:500}
.chips button[aria-pressed=true]{border-color:var(--red);color:var(--red);font-weight:600}
button:focus-visible,#q:focus-visible{outline:3px solid var(--hoenn);outline-offset:2px}
.legend{display:flex;flex-wrap:wrap;gap:16px;font-size:13px;color:var(--mute);padding-top:12px}
</style>
<header>
  <div class="wrap">
    <h1>Wild encounter tables</h1>
    <p id="src"></p>
    <div class="stats" id="stats"></div>
  </div>
</header>
<div class="wrap">
  <!--controls--><div class="controls">
    <div class="seg" id="ver" role="group" aria-label="Game version"></div>
    <input id="q" type="search" placeholder="Search a map or Pokémon" aria-label="Search a map or Pokémon">
    <div class="chips" id="cats" role="group" aria-label="Area type"></div>
  </div><!--/controls-->
  <div class="legend"><span><i class="g K"></i>Kanto</span><span><i class="g J"></i>Johto</span><span><i class="g H"></i>Hoenn</span><span>Chance = share of encounters for that method; level is the min–max across its slots.</span></div>
</div>
<style>
main{padding-block:8px 48px}
section h2{font-size:clamp(24px,3vw,32px);margin:32px 0 16px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,330px),1fr));gap:16px}
article{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px}
article h3{font-size:20px}
.sub{font-size:13px;color:var(--mute);margin:4px 0 8px}
.mh{display:flex;justify-content:space-between;font-size:13px;font-weight:600;color:var(--mute);margin:14px 0 4px;border-top:1px solid var(--line);padding-top:10px}
table{width:100%;border-collapse:collapse;font-size:14px}
td{padding:4px 0;vertical-align:middle}
td.lv{white-space:nowrap;color:var(--mute);width:4.6em;text-align:right;padding-right:10px}
td.pc{width:7.5em}
.bar{position:relative;height:22px;border-radius:5px;background:var(--line);overflow:hidden}
.bar span{position:absolute;inset:0 auto 0 0;background:var(--bar)}
.bar em{position:relative;font-style:normal;font-size:13px;padding-left:6px;line-height:22px;font-variant-numeric:tabular-nums}
.g{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:7px;background:var(--line)}
.g.K{background:var(--kanto)}.g.J{background:var(--johto)}.g.H{background:var(--hoenn)}
tr.hit td:first-child{font-weight:700;color:var(--red)}
.empty{padding:48px 0;color:var(--mute)}
.vnav{padding-block:16px;border-bottom:1px solid var(--line)}.vnav p{margin:4px 0}.vnav a{color:var(--ink)}
h2.ver{font-size:clamp(32px,4vw,44px);margin:40px 0 0;color:var(--red)}
</style>
<main class="wrap" id="list"></main>
<!--script--><script id="data" type="application/json">__DATA__</script>
<script>
{
const D = JSON.parse(document.getElementById('data').textContent);
const S = D.species, M = D.maps, meta = D.meta;
const esc = s => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const $ = id => document.getElementById(id);
let st = {v: meta.versions.includes('FireRed') ? 'FireRed' : meta.versions[0], q: '', c: 'All'};
try { Object.assign(st, JSON.parse(localStorage.getItem('enc-view') || '{}')); } catch (e) {}
if (!meta.versions.includes(st.v)) st.v = meta.versions[0];

$('src').textContent = 'Source: ' + meta.source + ' · generated ' + meta.generated;

function matches(m, q) {
  if (!q) return true;
  if (m.n.toLowerCase().includes(q)) return true;
  return m.m.some(x => x.rows.some(r => S[r[0]][0].toLowerCase().includes(q)));
}
function visible() {
  const q = st.q.trim().toLowerCase();
  return M.filter(m => m.v === st.v && (st.c === 'All' || m.c === st.c) && matches(m, q));
}
function card(m, q) {
  const sp = new Set(); m.m.forEach(x => x.rows.forEach(r => sp.add(r[0])));
  const j = [...sp].filter(i => S[i][1] === 'J').length, h = [...sp].filter(i => S[i][1] === 'H').length;
  const sub = sp.size + ' species' + (j ? ' · ' + j + ' Johto' : '') + (h ? ' · ' + h + ' Hoenn' : '');
  const blocks = m.m.map(x => '<div class="mh"><span>' + esc(x.l) + '</span><span>rate ' + esc(x.r) + '</span></div><table><tbody>' +
    x.rows.map(r => {
      const s = S[r[0]], hit = q && s[0].toLowerCase().includes(q);
      const lv = r[1] === r[2] ? 'Lv ' + r[1] : 'Lv ' + r[1] + '–' + r[2];
      return '<tr' + (hit ? ' class="hit"' : '') + '><td><i class="g ' + esc(s[1]) + '"></i>' + esc(s[0]) + '</td><td class="lv">' + esc(lv) +
        '</td><td class="pc"><div class="bar"><span style="width:' + Math.min(100, r[3]) + '%"></span><em>' + esc(r[3]) + '%</em></div></td></tr>';
    }).join('') + '</tbody></table>').join('');
  return '<article><h3>' + esc(m.n) + '</h3><div class="sub">' + esc(sub) + '</div>' + blocks + '</article>';
}
function render() {
  try { localStorage.setItem('enc-view', JSON.stringify({v: st.v, c: st.c})); } catch (e) {}
  $('ver').innerHTML = meta.versions.map(v => '<button data-v="' + esc(v) + '" aria-pressed="' + (v === st.v) + '">' + esc(v) + '</button>').join('');
  $('cats').innerHTML = ['All', ...meta.categories].map(c => '<button data-c="' + esc(c) + '" aria-pressed="' + (c === st.c) + '">' + esc(c) + '</button>').join('');
  const q = st.q.trim().toLowerCase(), vis = visible();
  const all = new Set(); vis.forEach(m => m.m.forEach(x => x.rows.forEach(r => all.add(r[0]))));
  const cnt = g => [...all].filter(i => S[i][1] === g).length;
  $('stats').innerHTML = [[vis.length, 'tables shown'], [all.size, 'distinct species'], [cnt('J'), 'Johto species'], [cnt('H'), 'Hoenn species']]
    .map(([n, l]) => '<div><b>' + n + '</b>' + l + '</div>').join('');
  $('list').innerHTML = vis.length ? meta.categories.map(c => {
    const ms = vis.filter(m => m.c === c);
    return ms.length ? '<section><h2>' + esc(c) + '</h2><div class="grid">' + ms.map(m => card(m, q)).join('') + '</div></section>' : '';
  }).join('') : '<p class="empty">No tables match.</p>';
}
$('ver').addEventListener('click', e => { const b = e.target.closest('button'); if (b) { st.v = b.dataset.v; render(); } });
$('cats').addEventListener('click', e => { const b = e.target.closest('button'); if (b) { st.c = b.dataset.c; render(); } });
$('q').addEventListener('input', e => { st.q = e.target.value; render(); });
addEventListener('claude:export', e => e.detail.setRows('#list', visible().flatMap(m => m.m.flatMap(x => x.rows.map(r => ({
  Map: m.n, Version: m.v, Method: x.l, Pokémon: S[r[0]][0], Levels: r[1] + '-' + r[2], Chance: r[3] + '%'
}))))));
render();
}
</script><!--/script-->
</body>
</html>
"""

if __name__ == "__main__":
    main()
