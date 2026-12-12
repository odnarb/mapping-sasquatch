"""Builds Mapping Sasquatch redesign artboards (.dc.html) with real BFRO data.

Outputs tpl/*.dc.html with @@asset@@ placeholders, assets/* files and boards.json.
Then run render.py for standalone previews and PNGs.
"""
import sys, os, json, math, collections, html
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from geo import *
import pins as P

OUT = os.path.dirname(os.path.abspath(__file__))
os.makedirs(os.path.join(OUT, 'assets'), exist_ok=True)
os.makedirs(os.path.join(OUT, 'tpl'), exist_ok=True)
A = lambda name: f'@@{name}@@'
esc = html.escape
fmt = lambda n: f'{n:,}'

FONT_LINK = ('<link rel="preconnect" href="https://fonts.googleapis.com">'
             '<link href="https://fonts.googleapis.com/css2?family=Rufina:wght@400;700&amp;family=Source+Sans+3:wght@400;500;600;700&amp;display=swap" rel="stylesheet">')
HELMET_CSS = """body{margin:0}
*{box-sizing:border-box}
a{color:#24493E}a:hover{color:#16302A}
button{font:inherit;cursor:pointer}input{font:inherit}
.cl{position:absolute;border-radius:50%;display:flex;align-items:center;justify-content:center;box-shadow:0 0 0 2px #fff,0 2px 6px rgba(22,48,42,.35)}
.cl b{border-radius:50%;background:#fff;display:flex;align-items:center;justify-content:center;font:700 13px/1 'Source Sans 3',sans-serif;color:#16302A;font-variant-numeric:tabular-nums}
.cl.dk{box-shadow:0 0 0 2px #0F1714,0 2px 6px rgba(0,0,0,.5)}.cl.dk b{background:#17241F;color:#EEF3EF}
.pin{position:absolute;width:32px;height:44px;margin:-43px 0 0 -16px}
.sw{appearance:none;width:38px;height:22px;border-radius:11px;background:#C3CBC5;position:relative;margin:0;flex:none}
.sw::before{content:'';position:absolute;top:3px;left:3px;width:16px;height:16px;border-radius:50%;background:#fff;box-shadow:0 1px 2px rgba(0,0,0,.25)}
.sw:checked{background:#24493E}.sw:checked::before{left:19px}
.ck{appearance:none;width:20px;height:20px;border-radius:5px;border:2px solid #7D8A83;position:relative;margin:0;flex:none;background:#fff}
.ck:checked{background:#24493E;border-color:#24493E}
.ck:checked::after{content:'';position:absolute;left:5px;top:1px;width:5px;height:10px;border:solid #fff;border-width:0 2px 2px 0;transform:rotate(45deg)}
.num{font-variant-numeric:tabular-nums}"""

# --------------------------------------------------------------------- icons
ICONS = {
    'search': '<circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/>',
    'sliders': '<path d="M4 6h9M17 6h3M4 12h3M11 12h9M4 18h11M19 18h1"/><circle cx="15" cy="6" r="2"/><circle cx="9" cy="12" r="2"/><circle cx="17" cy="18" r="2"/>',
    'down': '<path d="M6 9l6 6 6-6"/>',
    'plus': '<path d="M12 5v14M5 12h14"/>',
    'minus': '<path d="M5 12h14"/>',
    'locate': '<circle cx="12" cy="12" r="3"/><circle cx="12" cy="12" r="7.5"/><path d="M12 2v2.5M12 19.5V22M2 12h2.5M19.5 12H22"/>',
    'layers': '<path d="M12 3l9 5-9 5-9-5 9-5z"/><path d="M3 13l9 5 9-5"/><path d="M3 17.5l9 5 9-5" opacity=".0"/>',
    'x': '<path d="M6 6l12 12M18 6L6 18"/>',
    'back': '<path d="M19 12H5M11 6l-6 6 6 6"/>',
    'ext': '<path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>',
    'link': '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
    'menu': '<path d="M4 7h16M4 12h16M4 17h16"/>',
    'list': '<path d="M9 6h11M9 12h11M9 18h11"/><circle cx="4.5" cy="6" r=".6"/><circle cx="4.5" cy="12" r=".6"/><circle cx="4.5" cy="18" r=".6"/>',
    'map': '<path d="M9 4L3 6v14l6-2 6 2 6-2V4l-6 2-6-2z"/><path d="M9 4v14M15 6v14"/>',
    'info': '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>',
    'cal': '<rect x="3.5" y="5" width="17" height="15.5" rx="2"/><path d="M3.5 10h17M8 3v4M16 3v4"/>',
    'pin': '<path d="M12 21s-7-6.2-7-11a7 7 0 0 1 14 0c0 4.8-7 11-7 11z"/><circle cx="12" cy="10" r="2.5"/>',
    'check': '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    'sort': '<path d="M7 4v16M3.5 16.5L7 20l3.5-3.5M17 20V4M13.5 7.5L17 4l3.5 3.5"/>',
    'chev': '<path d="M9 6l6 6-6 6"/>',
}


def icon(name, size=18, color='currentColor', sw=1.9):
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="{sw}" '
            f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" style="flex:none">{ICONS[name]}</svg>')


# ------------------------------------------------------------- data shortcuts
BY_ID = {r['id']: r for r in REPORTS}
TOTAL = len(REPORTS)
MAPPED = sum(1 for r in REPORTS if r['position'])
LISTONLY = TOTAL - MAPPED
CLS_N = collections.Counter(cls(r) for r in REPORTS)
SEASON_N = collections.Counter((r['raw_date_fields'] or {}).get('season') for r in REPORTS)
FRESH_N = sum(1 for r in REPORTS if age(r) == 'fresh')
REC_N = sum(1 for r in REPORTS if r['reported_date'].get('value') and r['reported_date']['value'] >= LAST10)
OLD_N = sum(1 for r in REPORTS if r['reported_date'].get('value') and r['reported_date']['value'] < LAST10)
UNDATED_N = sum(1 for r in REPORTS if not r['reported_date'].get('value'))
SNAP = 'Sep 14, 2026'


def newest(reports, n):
    rs = [r for r in reports if r['reported_date'].get('value') and r['reported_date'].get('precision') == 'day'
          and '[' not in (r.get('nearest_town') or '')]
    rs.sort(key=lambda r: r['reported_date']['value'], reverse=True)
    return rs[:n]


# ------------------------------------------------------------- UI components
def badge(c, size=26, dark=False):
    fs = 13 if size >= 24 else 11
    if c == 'A':
        st = f'background:#24493E;color:#fff;border:2px solid #24493E'
    elif c == 'B':
        st = f'background:#fff;color:#24493E;border:2px solid #24493E'
    else:
        st = f'background:#fff;color:#5B6660;border:2px dashed #7D8A83'
    return (f'<span aria-label="Class {c}" style="flex:none;width:{size}px;height:{size}px;border-radius:50%;{st};'
            f'font-weight:700;font-size:{fs}px;display:inline-flex;align-items:center;justify-content:center">{c}</span>')


CLASS_LABEL = {'A': 'Direct sighting', 'B': 'Sounds, tracks or distant', 'C': 'Second-hand'}


def chip(label, active=False, caret=True, ico=None, count=None, h=34, fs=14, pad=12):
    if active:
        st = 'background:#24493E;color:#fff;border:1px solid #24493E'
    else:
        st = 'background:#fff;color:#1E2723;border:1px solid #C9D1CA'
    inner = ''
    if ico:
        inner += icon(ico, 16)
    inner += f'<span>{label}</span>'
    if count is not None:
        inner += f'<span class="num" style="font-weight:500;opacity:.75">{count}</span>'
    if caret:
        inner += icon('down', 14)
    return (f'<button type="button" style="height:{h}px;padding:0 {pad}px;border-radius:999px;{st};font-size:{fs}px;font-weight:600;'
            f'display:inline-flex;align-items:center;gap:6px;white-space:nowrap;flex:none">{inner}</button>')


def removable(label):
    return (f'<button type="button" style="height:32px;padding:0 8px 0 12px;border-radius:999px;background:#E3ECE6;color:#16302A;'
            f'border:1px solid #BFD0C5;font-size:14px;font-weight:600;display:inline-flex;align-items:center;gap:6px;white-space:nowrap">'
            f'{label}{icon("x", 15)}</button>')


def search_box(placeholder, h=46, value=None):
    val = f' value="{esc(value)}"' if value else ''
    return (f'<label style="display:flex;align-items:center;gap:10px;height:{h}px;padding:0 14px;border:1px solid #C9D1CA;'
            f'border-radius:12px;background:#FBFAF6;color:#4A5650">{icon("search", 18)}'
            f'<input type="search" aria-label="Search" placeholder="{esc(placeholder)}"{val} style="border:0;background:transparent;'
            f'outline:0;flex:1;min-width:0;font-size:15px;color:#1E2723"></label>')


def seg(options, active, fs=14, h=32, full=False):
    btns = []
    for o in options:
        if o == active:
            st = 'background:#fff;color:#16302A;font-weight:700;box-shadow:0 1px 3px rgba(22,48,42,.18)'
        else:
            st = 'background:transparent;color:#47524C;font-weight:500'
        grow = 'flex:1;' if full else ''
        btns.append(f'<button type="button" style="{grow}height:{h}px;padding:0 11px;border:0;border-radius:8px;{st};font-size:{fs}px;white-space:nowrap">{o}</button>')
    w = 'display:flex;width:100%' if full else 'display:inline-flex'
    return f'<div role="group" style="{w};background:#EEEDE6;border-radius:10px;padding:3px;gap:2px">{"".join(btns)}</div>'


def row(r, pad='12px 16px', title_fs=15, show_badge=True):
    c = cls(r)
    dot = ''
    if age(r) == 'fresh':
        dot = '<span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:#C2562E;margin-right:6px;vertical-align:1px" aria-hidden="true"></span>'
    title = esc(clean_title(r['title']))
    return (f'<button type="button" style="display:flex;gap:12px;width:100%;text-align:left;padding:{pad};border:0;'
            f'border-bottom:1px solid #EDEBE4;background:#fff;align-items:flex-start">'
            f'{badge(c) if show_badge else ""}<span style="display:flex;flex-direction:column;gap:3px;min-width:0">'
            f'<span style="font-size:{title_fs}px;font-weight:600;line-height:1.3;color:#1E2723">{title}</span>'
            f'<span style="font-size:13px;color:#5B6660">{dot}{esc(nice_date(r))} · {esc(place(r))}</span></span></button>')


def cluster_html(c, dark=False):
    s = c['size']
    p = round(c['a'] / c['n'] * 100)
    n = c['n']
    label = f'{n / 1000:.1f}k' if n >= 1000 else str(n)
    ca, cb = ('#CFE5D6', '#5E7A6C') if dark else ('#24493E', '#A9C4B5')
    fs = '' if s < 50 else ';font-size:15px'
    return (f'<div class="cl{" dk" if dark else ""}" style="left:{c["x"]:.0f}px;top:{c["y"]:.0f}px;width:{s}px;height:{s}px;'
            f'margin:-{s // 2}px 0 0 -{s // 2}px;background:conic-gradient({ca} 0 {p}%,{cb} 0)">'
            f'<b style="width:{s - 10}px;height:{s - 10}px{fs}">{label}</b></div>')


def pin_html(x, y, kind, dark=False):
    return f'<img class="pin" src="{A(kind)}" alt="" style="left:{x:.0f}px;top:{y:.0f}px">'


def markers(groups, dark=False, skip=lambda g: False):
    out = []
    for g in groups:
        if skip(g):
            continue
        if g['n'] == 1:
            r = g['reports'][0]
            k = P.pin_kind(r, age(r), cls(r))
            if dark:
                k = 'pin-a-dark.svg' if cls(r) == 'A' and age(r) != 'old' else ('pin-a-old-dark.svg' if cls(r) == 'A' else 'pin-b-dark.svg')
            out.append(pin_html(g['x'], g['y'], k))
        else:
            out.append(cluster_html(g, dark))
    return ''.join(out)


def map_btn(ico, label, size=44):
    return (f'<button type="button" aria-label="{label}" style="width:{size}px;height:{size}px;border-radius:12px;border:0;'
            f'background:#fff;color:#1E2723;box-shadow:0 2px 8px rgba(22,48,42,.2),0 0 0 1px rgba(22,48,42,.06);'
            f'display:flex;align-items:center;justify-content:center">{icon(ico, 20)}</button>')


def zoom_ctl():
    return ('<div style="display:flex;flex-direction:column;border-radius:12px;background:#fff;overflow:hidden;'
            'box-shadow:0 2px 8px rgba(22,48,42,.2),0 0 0 1px rgba(22,48,42,.06)">'
            f'<button type="button" aria-label="Zoom in" style="width:44px;height:44px;border:0;background:#fff;color:#1E2723;display:flex;align-items:center;justify-content:center;border-bottom:1px solid #E6E4DD">{icon("plus", 20)}</button>'
            f'<button type="button" aria-label="Zoom out" style="width:44px;height:44px;border:0;background:#fff;color:#1E2723;display:flex;align-items:center;justify-content:center">{icon("minus", 20)}</button></div>')


def hist_svg(hist, w, h, sel=None, base='#C7D5CC', on='#24493E'):
    n = len(hist)
    mx = max(c for _, c in hist) or 1
    bw = w / n
    bars = []
    for i, (y, c) in enumerate(hist):
        bh = max(1.5, c / mx * (h - 2)) if c else 0
        col = on if (sel is None or sel[0] <= y <= sel[1]) else base
        if bh:
            bars.append(f'<rect x="{i * bw + 0.5:.1f}" y="{h - bh:.1f}" width="{max(bw - 1.4, 1):.1f}" height="{bh:.1f}" rx="1" fill="{col}"/>')
    return f'<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" aria-hidden="true" style="display:block">{"".join(bars)}</svg>'


def axis(years, w, first=1950, last=2026, fs=12):
    n = last - first + 1
    labs = []
    for y in years:
        x = (y - first + 0.5) / n * w
        labs.append(f'<span class="num" style="position:absolute;left:{x:.0f}px;transform:translateX(-50%);font-size:{fs}px;color:#5B6660">{y}</span>')
    return f'<div style="position:relative;height:16px;width:{w}px">{"".join(labs)}</div>'


def time_strip(left, right_px, bottom, hist, active='All time', sel=None, note=None, width=1008):
    hw = width - 32
    note = note or f'1950–2026 shown · {fmt(UNDATED_N)} undated reports stay in All time'
    return (f'<section aria-label="Time filter" style="position:absolute;left:{left}px;right:{right_px}px;bottom:{bottom}px;'
            f'background:#fff;border-radius:14px;padding:12px 16px 10px;box-shadow:0 6px 22px rgba(22,48,42,.18),0 0 0 1px rgba(22,48,42,.06)">'
            f'<div style="display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:10px">'
            f'{seg(["All time", "Last 12 months", "Last 10 years", "Older than 10 years", "Custom range"], active, fs=13, h=30)}'
            f'<span style="font-size:13px;color:#5B6660">{note}</span></div>'
            f'{hist_svg(hist, hw, 40, sel)}{axis([1950, 1960, 1970, 1980, 1990, 2000, 2010, 2020], hw)}</section>')


def header(active='Map'):
    links = []
    for name in ['Map', 'About', 'Data & sources', 'Support the project']:
        if name == active:
            st = 'background:#E4ECE6;color:#16302A;font-weight:700'
        else:
            st = 'color:#3F4A44;font-weight:500'
        cur = ' aria-current="page"' if name == active else ''
        links.append(f'<a href="#"{cur} style="padding:8px 12px;border-radius:8px;text-decoration:none;font-size:15px;{st}">{name}</a>')
    return (f'<header style="position:absolute;left:0;top:0;right:0;height:56px;background:#FBFAF6;border-bottom:1px solid #E1DED4;'
            f'display:flex;align-items:center;gap:20px;padding:0 20px;z-index:3">'
            f'<a href="#" style="display:flex;align-items:center;gap:10px;text-decoration:none">'
            f'<img src="{A("mark.svg")}" alt="" style="width:22px;height:31px">'
            f'<span style="font-family:Rufina,serif;font-weight:700;font-size:21px;color:#16302A;letter-spacing:.2px">Mapping Sasquatch</span></a>'
            f'<nav aria-label="Main" style="display:flex;gap:2px;margin-left:8px">{"".join(links)}</nav>'
            f'<div style="margin-left:auto;display:flex;align-items:center;gap:14px">'
            f'<span style="font-size:13px;color:#5B6660">BFRO data snapshot · {SNAP}</span>'
            f'<a href="#" style="display:inline-flex;align-items:center;gap:8px;height:36px;padding:0 14px;border-radius:10px;'
            f'border:1px solid #C9D1CA;text-decoration:none;color:#1E2723;font-size:14px;font-weight:600">Submit a report'
            f'<span style="font-size:11px;font-weight:700;letter-spacing:.4px;text-transform:uppercase;background:#EEEDE6;color:#47524C;'
            f'padding:2px 6px;border-radius:5px">Soon</span></a></div></header>')


def page(title, w, h, body, bg='#EFEEE7'):
    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{esc(title)}</title>
<script src="./support.js"></script>
</head>
<body>
<x-dc>
<helmet>
{FONT_LINK}
<style>
{HELMET_CSS}
</style>
</helmet>
<div style="width:{w}px;height:{h}px;position:relative;overflow:hidden;font-family:'Source Sans 3',system-ui,sans-serif;color:#1E2723;background:{bg}">
{body}
</div>
</x-dc>
<script type="text/x-dc" data-dc-script data-props='{{"$preview":{{"width":{w},"height":{h}}}}}'>
class Component extends DCLogic {{
renderVals() {{
return {{}};
}}
}}
</script>
</body>
</html>
'''


ASSETS = {}


def save_asset(name, content, binary=False):
    ASSETS[name] = True
    mode = 'wb' if binary else 'w'
    with open(os.path.join(OUT, 'assets', name), mode, **({} if binary else {'encoding': 'utf-8'})) as f:
        f.write(content)


for k, s in P.all_pins().items():
    save_asset(k, s)

BOARDS = {}

# =============================================================== DESKTOP 1
MAP_TOP = 56
MW, MH = 1440, 844
v1 = View(MW, MH, -96.6, 38.6, 17, cx=900, cy=372)
save_asset('d1-map.svg', basemap_svg(v1))
g1 = cluster(v1, REPORTS, 50)
hist_all = year_hist(REPORTS)
rows1 = newest(REPORTS, 9)

d1_panel = f'''<aside aria-label="Reports" style="position:absolute;left:16px;top:72px;width:384px;bottom:16px;background:#fff;border-radius:16px;box-shadow:0 8px 28px rgba(22,48,42,.18),0 0 0 1px rgba(22,48,42,.06);display:flex;flex-direction:column;overflow:hidden;z-index:2">
<div style="padding:16px 16px 12px;display:flex;flex-direction:column;gap:12px;border-bottom:1px solid #EDEBE4">
{search_box('Search a place, county or report #')}
<div style="display:flex;flex-wrap:wrap;gap:8px">{chip('All classes', pad=11)}{chip('Any season', pad=11)}{chip('Filters', ico='sliders', caret=False, pad=11)}</div>
</div>
<div style="padding:14px 16px 12px;border-bottom:1px solid #EDEBE4">
<div style="display:flex;align-items:baseline;justify-content:space-between">
<div><span class="num" style="font-size:30px;font-weight:700;color:#16302A;letter-spacing:-.3px">{fmt(TOTAL)}</span> <span style="font-size:15px;color:#3F4A44">reports</span></div>
<button type="button" style="border:0;background:transparent;color:#24493E;font-size:14px;font-weight:600;display:inline-flex;align-items:center;gap:6px">{icon('sort', 16)}Newest first</button>
</div>
<p style="margin:2px 0 10px;font-size:13px;color:#5B6660">{fmt(MAPPED)} on the map · {fmt(LISTONLY)} list-only (no usable location)</p>
<label style="display:flex;align-items:center;gap:10px;font-size:14px;color:#2D3732"><input class="sw" type="checkbox">Only reports in the map view</label>
</div>
<div style="flex:1;overflow:hidden">{''.join(row(r) for r in rows1)}</div>
</aside>'''

key_rows = [
    (f'<span style="flex:none;width:24px;height:24px;border-radius:50%;background:conic-gradient(#24493E 0 55%,#A9C4B5 0);display:flex;align-items:center;justify-content:center"><span style="width:15px;height:15px;border-radius:50%;background:#fff"></span></span>', 'Group · ring shows Class A vs B'),
    (f'<img src="{A("pin-a.svg")}" alt="" style="width:19px;height:26px;flex:none;margin:0 2.5px">', 'Class A · direct sighting'),
    (f'<img src="{A("pin-b.svg")}" alt="" style="width:19px;height:26px;flex:none;margin:0 2.5px">', 'Class B · sounds, tracks, distant'),
    (f'<img src="{A("pin-a-old.svg")}" alt="" style="width:19px;height:26px;flex:none;margin:0 2.5px">', 'Faded · older than 10 years'),
    ('<span style="flex:none;width:24px;display:flex;justify-content:center"><span style="width:10px;height:10px;border-radius:50%;background:#C2562E;box-shadow:0 0 0 2px #fff,0 0 0 3px #E2C9BE"></span></span>', 'Dot · last 12 months'),
]
d1_key = (f'<section aria-label="Map key" style="position:absolute;right:16px;bottom:136px;width:246px;background:#fff;border-radius:14px;padding:12px 14px 12px;'
          f'box-shadow:0 6px 22px rgba(22,48,42,.18),0 0 0 1px rgba(22,48,42,.06);z-index:2">'
          f'<div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:6px"><h2 style="margin:0;font-size:14px;font-weight:700;color:#16302A">Map key</h2>'
          f'<button type="button" aria-label="Hide map key" style="width:28px;height:28px;border:0;background:transparent;color:#5B6660;display:flex;align-items:center;justify-content:center">{icon("x", 16)}</button></div>'
          + ''.join(f'<div style="display:flex;align-items:center;gap:10px;padding:5px 0;font-size:13px;color:#2D3732">{a}<span>{b}</span></div>' for a, b in key_rows)
          + '</section>')
ctl = (f'<div style="position:absolute;right:16px;top:72px;display:flex;flex-direction:column;gap:10px;z-index:2">'
       f'{map_btn("layers", "Map layers")}{map_btn("locate", "Show my location")}{zoom_ctl()}</div>')

d1 = (header() +
      f'<div style="position:absolute;left:0;top:{MAP_TOP}px;width:{MW}px;height:{MH}px;overflow:hidden">'
      f'<img src="{A("d1-map.svg")}" alt="Map of North America with grouped report locations" style="position:absolute;left:0;top:0;width:{MW}px;height:{MH}px">'
      f'{markers(g1)}</div>' + d1_panel + d1_key + ctl + time_strip(416, 16, 16, hist_all))
BOARDS['Main.dc.html'] = ('Desktop · Explore', 1440, 900, d1)

# =============================================================== DESKTOP 2
SEL = 78920
sel = BY_ID[SEL]
sd = detail(SEL)
v2 = View(MW, MH, sel['position']['lng'], sel['position']['lat'], 500, cx=930, cy=372)
save_asset('d2-map.svg', basemap_svg(v2))
g2 = cluster(v2, REPORTS, 58, exclude=(SEL,))
in2 = in_view(v2, REPORTS, x0=400, y0=0, x1=MW, y1=MH)
sx, sy = v2.xy(sel['position']['lng'], sel['position']['lat'])
g2 = [g for g in g2 if math.hypot(g['x'] - sx, g['y'] - sy + 20) > 40]
near = sorted(((miles(sel['position'], r['position']), r) for r in REPORTS if r['position'] and r['id'] != SEL), key=lambda t: t[0])
near10 = [t for t in near if t[0] <= 10]
excerpt = 'I was out camping with a buddy at the Wenatchee River…'


def fact(label, value, sub=None):
    s = f'<div style="font-size:13px;color:#5B6660;margin-top:2px">{sub}</div>' if sub else ''
    return (f'<div style="display:grid;grid-template-columns:92px 1fr;gap:12px;padding:9px 0;border-bottom:1px solid #EFEDE7">'
            f'<dt style="font-size:13px;font-weight:600;color:#5B6660;text-transform:uppercase;letter-spacing:.5px;padding-top:2px">{label}</dt>'
            f'<dd style="margin:0;font-size:15px;color:#1E2723">{value}{s}</dd></div>')


def near_row(d, r):
    return (f'<button type="button" style="display:flex;align-items:center;gap:10px;width:100%;text-align:left;padding:9px 0;border:0;border-bottom:1px solid #EFEDE7;background:transparent">'
            f'{badge(cls(r), 22)}<span style="flex:1;min-width:0;display:flex;flex-direction:column;gap:1px">'
            f'<span style="font-size:14px;font-weight:600;color:#1E2723;line-height:1.3">{esc(clean_title(r["title"]))}</span>'
            f'<span style="font-size:12.5px;color:#5B6660">{esc(nice_date(r))}</span></span>'
            f'<span class="num" style="font-size:13px;color:#47524C;white-space:nowrap">{d:.1f} mi</span></button>')


d2_panel = f'''<aside aria-label="Report details" style="position:absolute;left:16px;top:72px;width:384px;bottom:16px;background:#fff;border-radius:16px;box-shadow:0 8px 28px rgba(22,48,42,.18),0 0 0 1px rgba(22,48,42,.06);display:flex;flex-direction:column;overflow:hidden;z-index:2">
<div style="display:flex;align-items:center;justify-content:space-between;padding:10px 10px 10px 8px;border-bottom:1px solid #EDEBE4">
<button type="button" style="display:inline-flex;align-items:center;gap:8px;height:36px;padding:0 10px;border:0;border-radius:8px;background:transparent;color:#24493E;font-size:14px;font-weight:600">{icon('back', 18)}<span class="num">{fmt(len(in2))} reports in this view</span></button>
<button type="button" aria-label="Close report" style="width:36px;height:36px;border:0;border-radius:8px;background:transparent;color:#47524C;display:flex;align-items:center;justify-content:center">{icon('x', 18)}</button>
</div>
<div style="padding:18px 20px 0;flex:1;overflow:hidden">
<div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap">{badge('A', 26)}<span style="font-size:14px;font-weight:700;color:#24493E">Class A · Direct sighting</span><span style="font-size:13px;color:#5B6660">BFRO #{SEL}</span></div>
<h1 style="margin:12px 0 14px;font-family:Rufina,serif;font-weight:700;font-size:24px;line-height:1.22;color:#16302A">{esc(clean_title(sel['title']))}</h1>
<dl style="margin:0 0 16px;border-top:1px solid #EFEDE7">
{fact('When', 'June 26, 2025', 'Summer · exact day given')}
{fact('Where', 'Near Plain, WA', 'Chelan County · nearest road: Chiwawa Loop Rd')}
{fact('Map point', 'Approximate', 'From BFRO’s map file. No search area was published.')}
</dl>
<p style="margin:0 0 4px;font-size:13px;font-weight:600;color:#5B6660;text-transform:uppercase;letter-spacing:.5px">From the witness</p>
<p style="margin:0 0 12px;font-family:Rufina,serif;font-size:17px;line-height:1.5;color:#2D3732">“{excerpt}”</p>
<div style="display:flex;gap:8px;margin-bottom:20px">
<button type="button" style="height:40px;padding:0 14px;border-radius:10px;border:0;background:#24493E;color:#fff;font-size:14px;font-weight:600">Read the full account</button>
<a href="#" style="height:40px;padding:0 12px;border-radius:10px;border:1px solid #C9D1CA;color:#1E2723;font-size:14px;font-weight:600;text-decoration:none;display:inline-flex;align-items:center;gap:6px">BFRO page{icon('ext', 15)}</a>
<button type="button" aria-label="Copy link to this view" style="width:40px;height:40px;border-radius:10px;border:1px solid #C9D1CA;background:#fff;color:#1E2723;display:flex;align-items:center;justify-content:center">{icon('link', 17)}</button>
</div>
<div style="display:flex;align-items:baseline;justify-content:space-between"><h2 style="margin:0;font-size:15px;font-weight:700;color:#16302A">Nearby reports</h2><a href="#" class="num" style="font-size:13px;font-weight:600">All {len(near10)} within 10 mi</a></div>
{''.join(near_row(d, r) for d, r in near[:3])}
</div>
<p style="margin:0;padding:10px 20px;font-size:12px;color:#5B6660;background:#FBFAF6;border-top:1px solid #EDEBE4">Retrieved Sep 15, 2026. Dates and places are as reported, not independently verified.</p>
</aside>'''

sel_label = (f'<div style="position:absolute;left:{sx + 26:.0f}px;top:{sy - 50:.0f}px;background:#16302A;color:#fff;border-radius:8px;'
             f'padding:5px 9px;font-size:13px;font-weight:600;white-space:nowrap;box-shadow:0 2px 8px rgba(0,0,0,.25)">Jun 26, 2025 · Class A</div>')
d2 = (header() +
      f'<div style="position:absolute;left:0;top:{MAP_TOP}px;width:{MW}px;height:{MH}px;overflow:hidden">'
      f'<img src="{A("d2-map.svg")}" alt="Map of central Washington with report pins" style="position:absolute;left:0;top:0;width:{MW}px;height:{MH}px">'
      f'{markers(g2)}'
      f'<img src="{A("pin-sel.svg")}" alt="Selected report" style="position:absolute;left:{sx:.0f}px;top:{sy:.0f}px;width:44px;height:58px;margin:-56px 0 0 -22px">'
      f'{sel_label}</div>' + d2_panel +
      f'<div style="position:absolute;right:16px;top:72px;display:flex;flex-direction:column;gap:10px;z-index:2">'
      f'{map_btn("layers", "Map layers")}{map_btn("info", "Map key")}{map_btn("locate", "Show my location")}{zoom_ctl()}</div>'
      + time_strip(416, 16, 16, hist_all))
BOARDS['Desktop-Report.dc.html'] = ('Desktop · Report open', 1440, 900, d2)

# =============================================================== DESKTOP 3
WA = [r for r in REPORTS if r['region'] == 'WA']
wa10 = [r for r in WA if r['reported_date'].get('value') and r['reported_date']['value'] >= LAST10]
wa10ab = [r for r in wa10 if cls(r) in 'AB']
wa_cls = collections.Counter(cls(r) for r in wa10)
wa_season = collections.Counter((r['raw_date_fields'] or {}).get('season') for r in wa10ab)
wa_listonly = sum(1 for r in wa10ab if not r['position'])
v3 = View(MW, MH, -120.7, 47.3, 112, cx=930, cy=350)
save_asset('d3-map.svg', basemap_svg(v3))
g3 = cluster(v3, wa10ab, 46)
hist_wa = year_hist(WA)


def ck_row(label, sub, count, checked=True, extra=''):
    c = ' checked' if checked else ''
    return (f'<label style="display:flex;align-items:center;gap:12px;padding:10px 12px;border:1px solid {"#B9CDBF" if checked else "#E1DED4"};'
            f'border-radius:12px;background:{"#F3F7F4" if checked else "#fff"}">{extra}<input class="ck" type="checkbox"{c}>'
            f'<span style="flex:1;display:flex;flex-direction:column"><span style="font-size:15px;font-weight:600;color:#1E2723">{label}</span>'
            f'<span style="font-size:13px;color:#5B6660">{sub}</span></span><span class="num" style="font-size:14px;color:#47524C">{count}</span></label>')


def season_btn(name, count, on=True):
    st = 'background:#E3ECE6;border:1px solid #B9CDBF;color:#16302A' if on else 'background:#fff;border:1px solid #D5D9D2;color:#47524C'
    return (f'<button type="button" aria-pressed="{"true" if on else "false"}" style="height:40px;border-radius:10px;{st};font-size:14px;font-weight:600;'
            f'display:flex;align-items:center;justify-content:center;gap:6px">{name}<span class="num" style="font-weight:500;opacity:.75">{count}</span></button>')


def group_title(t, right=''):
    return (f'<div style="display:flex;align-items:baseline;justify-content:space-between;margin:0 0 10px">'
            f'<h3 style="margin:0;font-size:13px;font-weight:700;color:#16302A;text-transform:uppercase;letter-spacing:.7px">{t}</h3>{right}</div>')


def filters_body(compact=False):
    seasons = ''.join(season_btn(s, wa_season[s]) for s in ['Spring', 'Summer', 'Fall', 'Winter'])
    return f'''<div style="display:flex;flex-direction:column;gap:22px">
<div>{group_title('When', '<span style="font-size:13px;color:#5B6660">Dec 11, 2016 – today</span>')}
<div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px">
{''.join(f'<button type="button" aria-pressed="{"true" if o == "Last 10 years" else "false"}" style="height:40px;border-radius:10px;font-size:14px;font-weight:600;{"background:#24493E;color:#fff;border:1px solid #24493E" if o == "Last 10 years" else "background:#fff;color:#2D3732;border:1px solid #D5D9D2"}">{o}</button>' for o in ["All time", "Last 12 months", "Last 10 years", "Older than 10 years"])}
</div>
<button type="button" style="margin-top:8px;border:0;background:transparent;padding:4px 0;color:#24493E;font-size:14px;font-weight:600;display:inline-flex;align-items:center;gap:6px">{icon('cal', 16)}Pick exact dates…</button>
</div>
<div>{group_title('Class', '<a href="#" style="font-size:13px;font-weight:600">What do classes mean?</a>')}
<div style="display:flex;flex-direction:column;gap:8px">
{ck_row('Class A', 'Direct sighting', wa_cls['A'], True, badge('A', 24))}
{ck_row('Class B', 'Sounds, tracks or a distant view', wa_cls['B'], True, badge('B', 24))}
{ck_row('Class C', 'Second-hand account', wa_cls['C'], False, badge('C', 24))}
</div></div>
<div>{group_title('Season')}<div style="display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px">{seasons}</div></div>
<div>{group_title('Sources & collections')}
{ck_row('BFRO', 'Public report database', len(wa10ab), True)}
<p style="margin:8px 2px 0;font-size:13px;color:#5B6660">Coming later: NAWAC, John Green, Bobbie Short. They appear here once imported and checked.</p>
</div>
<div>{group_title('Location')}
<label style="display:flex;align-items:center;gap:12px;font-size:15px;color:#1E2723"><input class="sw" type="checkbox" checked><span style="flex:1">Include list-only reports<span style="display:block;font-size:13px;color:#5B6660">No usable map location, still searchable</span></span><span class="num" style="font-size:14px;color:#47524C">{wa_listonly}</span></label>
</div>
</div>'''


d3_panel = f'''<aside aria-label="Filters" style="position:absolute;left:16px;top:72px;width:384px;bottom:16px;background:#fff;border-radius:16px;box-shadow:0 8px 28px rgba(22,48,42,.18),0 0 0 1px rgba(22,48,42,.06);display:flex;flex-direction:column;overflow:hidden;z-index:2">
<div style="display:flex;align-items:center;justify-content:space-between;padding:12px 12px 12px 18px;border-bottom:1px solid #EDEBE4">
<h2 style="margin:0;font-family:Rufina,serif;font-size:22px;color:#16302A">Filters</h2>
<div style="display:flex;align-items:center;gap:4px"><button type="button" style="height:34px;padding:0 10px;border:0;background:transparent;color:#24493E;font-size:14px;font-weight:600">Reset all</button>
<button type="button" aria-label="Close filters" style="width:36px;height:36px;border:0;border-radius:8px;background:transparent;color:#47524C;display:flex;align-items:center;justify-content:center">{icon('x', 18)}</button></div>
</div>
<div style="padding:12px 18px;border-bottom:1px solid #EDEBE4;display:flex;flex-wrap:wrap;gap:6px">{removable('Washington')}{removable('Last 10 years')}{removable('Class A, B')}</div>
<div style="padding:18px;flex:1;overflow:hidden">{filters_body()}</div>
<div style="padding:12px 18px;border-top:1px solid #EDEBE4;display:flex;align-items:center;gap:12px;background:#FBFAF6">
<span style="font-size:13px;color:#5B6660;flex:1">Map updates as you choose</span>
<button type="button" class="num" style="height:44px;padding:0 18px;border-radius:12px;border:0;background:#24493E;color:#fff;font-size:15px;font-weight:700">Show {len(wa10ab)} reports</button>
</div></aside>'''
scope = (f'<div style="position:absolute;left:{930 - 150}px;top:76px;width:300px;display:flex;justify-content:center;z-index:2">'
         f'<span class="num" style="background:#16302A;color:#fff;border-radius:999px;padding:7px 14px;font-size:14px;font-weight:600;box-shadow:0 2px 10px rgba(0,0,0,.2)">'
         f'Washington · {len(wa10ab)} reports · {sum(1 for r in wa10ab if r["position"])} on map</span></div>')
d3 = (header() +
      f'<div style="position:absolute;left:0;top:{MAP_TOP}px;width:{MW}px;height:{MH}px;overflow:hidden">'
      f'<img src="{A("d3-map.svg")}" alt="Map of Washington with filtered report groups" style="position:absolute;left:0;top:0;width:{MW}px;height:{MH}px">'
      f'{markers(g3)}</div>' + d3_panel + scope +
      f'<div style="position:absolute;right:16px;top:72px;display:flex;flex-direction:column;gap:10px;z-index:2">'
      f'{map_btn("layers", "Map layers")}{map_btn("info", "Map key")}{map_btn("locate", "Show my location")}{zoom_ctl()}</div>'
      + time_strip(416, 16, 16, hist_wa, active='Last 10 years', sel=(2017, 2026),
                   note=f'Washington, 1950–2026 · highlighted: last 10 years'))
BOARDS['Desktop-Filters.dc.html'] = ('Desktop · Filters', 1440, 900, d3)

# =============================================================== MOBILE common
PW, PH = 390, 844


def m_search(value=None, badge_n=None):
    b = ''
    if badge_n:
        b = (f'<span class="num" style="position:absolute;top:5px;right:5px;min-width:18px;height:18px;border-radius:9px;background:#C2562E;'
             f'color:#fff;font-size:11px;font-weight:700;display:flex;align-items:center;justify-content:center;padding:0 4px">{badge_n}</span>')
    val = f' value="{esc(value)}"' if value else ''
    return (f'<div style="position:absolute;left:12px;right:12px;top:12px;height:52px;background:#fff;border-radius:26px;display:flex;align-items:center;'
            f'gap:2px;padding:0 4px;box-shadow:0 4px 16px rgba(22,48,42,.22),0 0 0 1px rgba(22,48,42,.06);z-index:3">'
            f'<button type="button" aria-label="Menu" style="width:44px;height:44px;border:0;border-radius:22px;background:transparent;color:#1E2723;display:flex;align-items:center;justify-content:center">{icon("menu", 21)}</button>'
            f'<input type="search" aria-label="Search" placeholder="Search a place or report #"{val} style="flex:1;min-width:0;border:0;outline:0;background:transparent;font-size:16px;color:#1E2723">'
            f'<button type="button" aria-label="Filters" style="position:relative;width:44px;height:44px;border:0;border-radius:22px;background:#EEF3EF;color:#16302A;display:flex;align-items:center;justify-content:center">{icon("sliders", 20)}{b}</button></div>')


def m_chips(items):
    return (f'<div style="position:absolute;left:0;right:0;top:74px;display:flex;gap:8px;padding:0 12px;overflow:hidden;z-index:3">'
            f'{"".join(items)}</div>')


def sheet(top, inner, radius=22):
    return (f'<section style="position:absolute;left:0;right:0;top:{top}px;bottom:0;background:#fff;border-radius:{radius}px {radius}px 0 0;'
            f'box-shadow:0 -6px 24px rgba(22,48,42,.2);z-index:4;display:flex;flex-direction:column;overflow:hidden">'
            f'<div style="display:flex;justify-content:center;padding:8px 0 4px"><span style="width:40px;height:5px;border-radius:3px;background:#CBD1CC" aria-hidden="true"></span></div>'
            f'{inner}</section>')


# =============================================================== MOBILE 1
vm1 = View(PW, PH, -96.0, 39.5, 6.0, cx=195, cy=330)
save_asset('m1-map.svg', basemap_svg(vm1))
gm1 = cluster(vm1, REPORTS, 38)
m1_sheet = sheet(650, f'''<div style="padding:4px 18px 0">
<div style="display:flex;align-items:center;justify-content:space-between">
<div><span class="num" style="font-size:27px;font-weight:700;color:#16302A;letter-spacing:-.3px">{fmt(TOTAL)}</span> <span style="font-size:15px;color:#3F4A44">reports</span></div>
<button type="button" style="height:40px;padding:0 14px;border-radius:20px;border:1px solid #C9D1CA;background:#fff;color:#1E2723;font-size:14px;font-weight:600;display:inline-flex;align-items:center;gap:6px">{icon('list', 17)}List</button>
</div>
<p style="margin:0 0 12px;font-size:13px;color:#5B6660">{fmt(MAPPED)} on the map · {fmt(LISTONLY)} list-only</p>
{seg(['All time', '12 mo', '10 yrs', 'Older'], 'All time', fs=14, h=34, full=True)}
</div>
<div style="margin-top:10px;border-top:1px solid #EDEBE4">{row(rows1[0], pad='12px 18px')}</div>''')
m1 = (f'<img src="{A("m1-map.svg")}" alt="Map of North America with grouped report locations" style="position:absolute;left:0;top:0;width:{PW}px;height:{PH}px">'
      + markers(gm1) + m_search() + m_chips([chip('All classes', h=36), chip('Any season', h=36), chip('BFRO', h=36), chip('Washington', h=36)]) +
      f'<div style="position:absolute;right:12px;top:540px;display:flex;flex-direction:column;gap:10px;z-index:3">{map_btn("layers", "Map layers")}{map_btn("locate", "Show my location")}</div>'
      + m1_sheet)
BOARDS['Mobile-Explore.dc.html'] = ('Mobile · Explore', PW, PH, m1)

# =============================================================== MOBILE 2
vm2 = View(PW, PH, sel['position']['lng'], sel['position']['lat'], 300, cx=200, cy=250)
save_asset('m2-map.svg', basemap_svg(vm2))
gm2 = cluster(vm2, REPORTS, 46, exclude=(SEL,))
mx2, my2 = vm2.xy(sel['position']['lng'], sel['position']['lat'])
gm2 = [g for g in gm2 if math.hypot(g['x'] - mx2, g['y'] - my2 + 20) > 40]
m2_sheet = sheet(356, f'''<div style="padding:2px 18px 0;flex:1;overflow:hidden">
<div style="display:flex;align-items:center;gap:8px">{badge('A', 24)}<span style="font-size:14px;font-weight:700;color:#24493E">Class A · Direct sighting</span>
<button type="button" aria-label="Close report" style="margin-left:auto;width:40px;height:40px;border:0;border-radius:20px;background:#F1F0EA;color:#2D3732;display:flex;align-items:center;justify-content:center">{icon('x', 18)}</button></div>
<h1 style="margin:6px 0 12px;font-family:Rufina,serif;font-weight:700;font-size:23px;line-height:1.22;color:#16302A">{esc(clean_title(sel['title']))}</h1>
<div style="display:flex;flex-direction:column;gap:8px;margin-bottom:14px">
<div style="display:flex;gap:10px;align-items:center;font-size:15px;color:#1E2723">{icon('cal', 18, '#5B6660')}June 26, 2025 <span style="color:#5B6660">· Summer</span></div>
<div style="display:flex;gap:10px;align-items:center;font-size:15px;color:#1E2723">{icon('pin', 18, '#5B6660')}Near Plain, WA <span style="color:#5B6660">· Chelan Co.</span></div>
<div style="display:flex;gap:10px;align-items:center;font-size:14px;color:#5B6660">{icon('info', 18, '#5B6660')}Approximate map point · BFRO #{SEL}</div>
</div>
<p style="margin:0 0 14px;font-family:Rufina,serif;font-size:17px;line-height:1.5;color:#2D3732">“{excerpt}”</p>
<div style="display:grid;grid-template-columns:1fr auto auto;gap:8px">
<button type="button" style="height:46px;border-radius:12px;border:0;background:#24493E;color:#fff;font-size:15px;font-weight:700">Read full account</button>
<a href="#" aria-label="Open on BFRO" style="width:46px;height:46px;border-radius:12px;border:1px solid #C9D1CA;color:#1E2723;display:flex;align-items:center;justify-content:center">{icon('ext', 18)}</a>
<button type="button" aria-label="Share this view" style="width:46px;height:46px;border-radius:12px;border:1px solid #C9D1CA;background:#fff;color:#1E2723;display:flex;align-items:center;justify-content:center">{icon('link', 18)}</button>
</div>
<div style="display:flex;align-items:center;justify-content:space-between;margin-top:18px;padding-top:12px;border-top:1px solid #EDEBE4">
<span style="font-size:15px;font-weight:700;color:#16302A">Nearby reports</span><span class="num" style="font-size:14px;font-weight:600;color:#24493E">{len(near10)} within 10 mi</span></div>
</div>''')
m2 = (f'<img src="{A("m2-map.svg")}" alt="Map near Plain, Washington with report pins" style="position:absolute;left:0;top:0;width:{PW}px;height:{PH}px">'
      + markers(gm2) +
      f'<img src="{A("pin-sel.svg")}" alt="Selected report" style="position:absolute;left:{mx2:.0f}px;top:{my2:.0f}px;width:44px;height:58px;margin:-56px 0 0 -22px">'
      + m_search(value='Chelan County, WA') +
      f'<div style="position:absolute;right:12px;top:248px;display:flex;flex-direction:column;gap:10px;z-index:3">{map_btn("layers", "Map layers")}{map_btn("locate", "Show my location")}</div>'
      + m2_sheet)
BOARDS['Mobile-Report.dc.html'] = ('Mobile · Report', PW, PH, m2)

# =============================================================== MOBILE 3
vm3 = View(PW, PH, -120.5, 47.4, 45, cx=195, cy=60)
save_asset('m3-map.svg', basemap_svg(vm3))
m3_body = f'''<div style="display:flex;align-items:center;justify-content:space-between;padding:2px 10px 10px 18px;border-bottom:1px solid #EDEBE4">
<h2 style="margin:0;font-family:Rufina,serif;font-size:23px;color:#16302A">Filters</h2>
<div style="display:flex;gap:2px"><button type="button" style="height:40px;padding:0 10px;border:0;background:transparent;color:#24493E;font-size:15px;font-weight:600">Reset</button>
<button type="button" aria-label="Close filters" style="width:40px;height:40px;border:0;border-radius:20px;background:#F1F0EA;color:#2D3732;display:flex;align-items:center;justify-content:center">{icon('x', 18)}</button></div></div>
<div style="padding:16px 18px;flex:1;overflow:hidden">
<div style="margin-bottom:18px">{group_title('Where')}<label style="display:flex;align-items:center;gap:10px;height:46px;padding:0 14px;border:1px solid #C9D1CA;border-radius:12px;background:#FBFAF6;font-size:15px;color:#1E2723">{icon('pin', 18, '#5B6660')}<span style="flex:1">Washington</span>{icon('down', 16, '#5B6660')}</label></div>
{filters_body(True)}
</div>
<div style="padding:12px 18px 18px;border-top:1px solid #EDEBE4;background:#fff">
<button type="button" class="num" style="width:100%;height:52px;border-radius:14px;border:0;background:#24493E;color:#fff;font-size:16px;font-weight:700">Show {len(wa10ab)} reports</button></div>'''
m3 = (f'<img src="{A("m3-map.svg")}" alt="" style="position:absolute;left:0;top:0;width:{PW}px;height:{PH}px">'
      f'<div style="position:absolute;inset:0;background:rgba(22,35,30,.42);z-index:3"></div>' + sheet(52, m3_body))
BOARDS['Mobile-Filters.dc.html'] = ('Mobile · Filters', PW, PH, m3)

# =============================================================== MOBILE 4
rows4 = newest(REPORTS, 9)
m4_body = f'''<div style="padding:2px 18px 12px;border-bottom:1px solid #EDEBE4">
<div style="display:flex;align-items:center;justify-content:space-between">
<div><span class="num" style="font-size:27px;font-weight:700;color:#16302A;letter-spacing:-.3px">{fmt(TOTAL)}</span> <span style="font-size:15px;color:#3F4A44">reports</span></div>
<button type="button" style="border:0;background:transparent;color:#24493E;font-size:14px;font-weight:600;display:inline-flex;align-items:center;gap:6px;height:40px">{icon('sort', 16)}Newest</button></div>
<p style="margin:0;font-size:13px;color:#5B6660">{fmt(MAPPED)} on the map · {fmt(LISTONLY)} list-only</p></div>
<div style="flex:1;overflow:hidden">{''.join(row(r, pad='12px 18px') for r in rows4)}</div>'''
m4 = (f'<img src="{A("m1-map.svg")}" alt="" style="position:absolute;left:0;top:0;width:{PW}px;height:{PH}px">'
      + m_search() + m_chips([chip('All time', h=36), chip('All classes', h=36), chip('Any season', h=36), chip('BFRO', h=36)]) + sheet(124, m4_body) +
      f'<button type="button" style="position:absolute;left:50%;bottom:22px;transform:translateX(-50%);height:48px;padding:0 20px;border-radius:24px;border:0;'
      f'background:#16302A;color:#fff;font-size:15px;font-weight:700;display:flex;align-items:center;gap:8px;box-shadow:0 6px 18px rgba(0,0,0,.3);z-index:5">{icon("map", 18)}Show map</button>')
BOARDS['Mobile-List.dc.html'] = ('Mobile · List', PW, PH, m4)

exec(open(os.path.join(OUT, 'build_sys.py'), encoding='utf-8').read())
json.dump({'boards': {k: [t, w, h] for k, (t, w, h, _) in BOARDS.items()}}, open(os.path.join(OUT, 'boards.json'), 'w'))
for name, (title, w, h, body) in BOARDS.items():
    bg = '#F8F7F3' if name in ('Pins-and-markers.dc.html', 'Foundations.dc.html') else '#EFEEE7'
    open(os.path.join(OUT, 'tpl', name), 'w', encoding='utf-8').write(page(title, w, h, body, bg=bg))

STATS = dict(total=TOTAL, mapped=MAPPED, listonly=LISTONLY, cls=CLS_N, fresh=FRESH_N, rec=REC_N, old=OLD_N, undated=UNDATED_N,
             wa10ab=len(wa10ab), wa_cls=wa_cls, near10=len(near10), in2=len(in2), g1=len(g1), g2=len(g2))
print(json.dumps(STATS, default=str))
