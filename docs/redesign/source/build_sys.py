# Executed inside build.py: pins & markers sheet and foundations board.
import numpy as np
from PIL import Image, ImageFilter


def card(inner, w=None, pad=16, bg='#fff'):
    ws = f'width:{w}px;' if w else ''
    return f'<div style="{ws}background:{bg};border:1px solid #E2DFD6;border-radius:16px;padding:{pad}px">{inner}</div>'


def sec_title(t, sub=None):
    s = f'<p style="margin:4px 0 0;font-size:15px;color:#5B6660;max-width:760px">{sub}</p>' if sub else ''
    return f'<div style="margin:0 0 18px"><h2 style="margin:0;font-family:Rufina,serif;font-size:28px;color:#16302A">{t}</h2>{s}</div>'


def pin_card(imgs, name, desc, dark=False):
    tile_bg = '#1B2521' if dark else '#EFEEE7'
    im = ''.join(f'<img src="{A(i)}" alt="" style="width:{w}px;height:{h}px">' for i, w, h in imgs)
    tc = '#EEF3EF' if dark else '#16302A'
    return (f'<div style="background:#fff;border:1px solid #E2DFD6;border-radius:16px;overflow:hidden;display:flex;flex-direction:column">'
            f'<div style="height:132px;background:{tile_bg};display:flex;align-items:center;justify-content:center;gap:10px">{im}</div>'
            f'<div style="padding:12px 14px 14px"><h3 style="margin:0 0 4px;font-size:15px;font-weight:700;color:#16302A">{name}</h3>'
            f'<p style="margin:0;font-size:13px;line-height:1.4;color:#5B6660">{desc}</p></div></div>')


def tile(name, view, groups, caption=None, dark=False, extra='', w=None, h=None, theme=None):
    save_asset(name, basemap_svg(view, theme or ('dark' if dark else 'light')))
    w = w or view.W; h = h or view.H
    cap = f'<p style="margin:8px 2px 0;font-size:14px;color:#2D3732"><b style="color:#16302A">{caption[0]}</b> · {caption[1]}</p>' if caption else ''
    return (f'<figure style="margin:0"><div style="position:relative;width:{w}px;height:{h}px;border-radius:14px;overflow:hidden;'
            f'box-shadow:0 0 0 1px rgba(22,48,42,.12)"><img src="{A(name)}" alt="" style="position:absolute;left:0;top:0;width:{w}px;height:{h}px">'
            f'{markers(groups, dark)}{extra}</div>{cap}</figure>')


arrow = (f'<div style="flex:none;width:28px;display:flex;align-items:center;justify-content:center;height:200px;color:#7D8A83">{icon("chev", 22)}</div>')

# ----- zoom tiles (300 x 200)
TW, TH = 296, 200
z1 = View(TW, TH, -104, 41.5, 7.5)
z2 = View(TW, TH, -120.6, 47.35, 40)
z3 = View(TW, TH, -120.75, 47.65, 170)
z4 = View(TW, TH, sel['position']['lng'], sel['position']['lat'], 560, cy=125)
gz1 = cluster(z1, REPORTS, 30)
gz2 = cluster(z2, REPORTS, 34)
gz3 = cluster(z3, REPORTS, 40)
gz4 = cluster(z4, REPORTS, 50, exclude=(SEL,))
zx, zy = z4.xy(sel['position']['lng'], sel['position']['lat'])
gz4 = [g for g in gz4 if math.hypot(g['x'] - zx, g['y'] - zy + 20) > 40]
sel4 = (f'<img src="{A("pin-sel.svg")}" alt="" style="position:absolute;left:{zx:.0f}px;top:{zy:.0f}px;width:44px;height:58px;margin:-56px 0 0 -22px">'
        f'<div style="position:absolute;left:{zx + 24:.0f}px;top:{zy - 50:.0f}px;background:#16302A;color:#fff;border-radius:7px;padding:4px 8px;font-size:12px;font-weight:600;white-space:nowrap">Jun 26, 2025 · Class A</div>')
zoom_row = (f'<div style="display:flex;align-items:flex-start;gap:6px">'
            f'{tile("z1.svg", z1, gz1, ("Country", "groups only"))}{arrow}'
            f'{tile("z2.svg", z2, gz2, ("State", "groups split as you zoom"))}{arrow}'
            f'{tile("z3.svg", z3, gz3, ("Area", "single pins appear"))}{arrow}'
            f'{tile("z4.svg", z4, gz4, ("Selected", "gold pin + label, panel opens"), extra=sel4)}</div>')

# ----- light & dark tiles (628 x 300)
LW, LH = 628, 300
ld = View(LW, LH, -121.05, 47.45, 260, cx=314, cy=150)
gld = cluster(ld, REPORTS, 46)
light_dark = (f'<div style="display:flex;gap:24px">'
              f'{tile("ld-light.svg", ld, gld, ("Light map", "default; land and water muted so pins lead"))}'
              f'{tile("ld-dark.svg", ld, gld, ("Dark map", "pins and rings flip to light fills"), dark=True)}</div>')

# ----- popovers
PWT, PHT = 400, 260
hv = View(PWT, PHT, sel['position']['lng'], sel['position']['lat'], 700, cx=200, cy=200)
hover_card = (f'<div style="position:absolute;left:62px;top:24px;width:276px;background:#fff;border-radius:12px;padding:12px 14px;'
              f'box-shadow:0 8px 24px rgba(22,48,42,.25),0 0 0 1px rgba(22,48,42,.08)">'
              f'<div style="display:flex;align-items:center;gap:8px;margin-bottom:4px">{badge("A", 20)}<span style="font-size:12.5px;font-weight:700;color:#24493E">Class A</span><span style="font-size:12.5px;color:#5B6660">· Jun 26, 2025</span></div>'
              f'<p style="margin:0 0 4px;font-size:14px;font-weight:600;line-height:1.3;color:#1E2723">{esc(clean_title(sel["title"]))}</p>'
              f'<p style="margin:0;font-size:12.5px;color:#5B6660">Plain, WA · Chelan Co. · click to open</p></div>'
              f'<img src="{A("pin-a.svg")}" alt="" style="position:absolute;left:200px;top:200px;width:32px;height:44px;margin:-43px 0 0 -16px">')
same = [BY_ID[i] for i in (1680, 1681, 1682)]
sv = View(PWT, PHT, same[0]['position']['lng'], same[0]['position']['lat'], 700, cx=200, cy=248)
same_list = ''.join(f'<div style="display:flex;gap:8px;align-items:flex-start;padding:7px 0;border-top:1px solid #EFEDE7">{badge(cls(r), 20)}'
                    f'<span style="font-size:12.5px;line-height:1.3;color:#1E2723"><b style="font-weight:600">{esc(nice_date(r))}</b> · #{r["id"]}</span></div>' for r in same)
same_pop = (f'<div style="position:absolute;left:70px;top:8px;width:260px;background:#fff;border-radius:12px;padding:10px 12px 4px;'
            f'box-shadow:0 8px 24px rgba(22,48,42,.25),0 0 0 1px rgba(22,48,42,.08)">'
            f'<p style="margin:0 0 6px;font-size:13px;font-weight:700;color:#16302A">3 reports at this exact point</p>'
            f'<p style="margin:0 0 6px;font-size:12.5px;line-height:1.35;color:#5B6660">{esc(clean_title(same[0]["title"])[:58])}…</p>{same_list}</div>'
            f'<img src="{A("pin-stack.svg")}" alt="" style="position:absolute;left:200px;top:250px;width:32px;height:44px;margin:-43px 0 0 -16px">')
bnd = detail(1996)
ring = bnd['boundary_rings'][0]
bc_lng = sum(p['lng'] for p in ring[:-1]) / 4; bc_lat = sum(p['lat'] for p in ring[:-1]) / 4
bv = View(PWT, PHT, bc_lng, bc_lat, 11000, cx=200, cy=150)
pts = ' '.join(f'{bv.xy(p["lng"], p["lat"])[0]:.0f},{bv.xy(p["lng"], p["lat"])[1]:.0f}' for p in ring)
bpx, bpy = bv.xy(BY_ID[1996]['position']['lng'], BY_ID[1996]['position']['lat'])
bnd_extra = (f'<svg width="{PWT}" height="{PHT}" style="position:absolute;left:0;top:0" aria-hidden="true"><polygon points="{pts}" fill="#24493E" fill-opacity=".10" stroke="#24493E" stroke-width="2" stroke-dasharray="6 4"/></svg>'
             f'<img src="{A("pin-b-old.svg")}" alt="" style="position:absolute;left:{bpx:.0f}px;top:{bpy:.0f}px;width:32px;height:44px;margin:-43px 0 0 -16px">'
             f'<span style="position:absolute;left:12px;top:12px;background:#fff;border-radius:8px;padding:5px 9px;font-size:12.5px;font-weight:600;color:#16302A;box-shadow:0 2px 8px rgba(22,48,42,.2)">Area published by BFRO · #1996</span>')


def pop_tile(name, view, extra, cap):
    save_asset(name, basemap_svg(view))
    return (f'<figure style="margin:0"><div style="position:relative;width:{PWT}px;height:{PHT}px;border-radius:14px;overflow:hidden;box-shadow:0 0 0 1px rgba(22,48,42,.12)">'
            f'<img src="{A(name)}" alt="" style="position:absolute;left:0;top:0;width:{PWT}px;height:{PHT}px">{extra}</div>'
            f'<p style="margin:8px 2px 0;font-size:14px;color:#2D3732"><b style="color:#16302A">{cap[0]}</b> · {cap[1]}</p></figure>')


pops = (f'<div style="display:flex;gap:24px">'
        f'{pop_tile("pop-hover.svg", hv, hover_card, ("Hover / focus card", "title, class and date before you commit to a click"))}'
        f'{pop_tile("pop-same.svg", sv, same_pop, ("Same exact point", "list instead of endless zoom or fake offsets"))}'
        f'{pop_tile("pop-bnd.svg", bv, bnd_extra, ("Source area", "drawn only when the source published one"))}</div>')

# ----- density thumbnail
DW, DH = 300, 190
dv = View(DW, DH, -120.6, 47.35, 40)
S2 = 2
grid = np.zeros((DH * S2, DW * S2), dtype=np.float64)
for r in REPORTS:
    if r['position']:
        x, y = dv.xy(r['position']['lng'], r['position']['lat'])
        if 0 <= x < DW and 0 <= y < DH:
            grid[int(y * S2), int(x * S2)] += 1
sig = 16
k = np.arange(-3 * sig, 3 * sig + 1)
kern = np.exp(-(k ** 2) / (2 * sig * sig)); kern /= kern.sum()
grid = np.apply_along_axis(lambda m: np.convolve(m, kern, mode='same'), 0, grid)
grid = np.apply_along_axis(lambda m: np.convolve(m, kern, mode='same'), 1, grid)
a = grid / (np.percentile(grid[grid > 0], 99.5) or 1)
a = np.clip(a, 0, 1) ** 0.6
stops = [(0, (169, 196, 181)), (0.5, (62, 110, 94)), (1, (22, 48, 42))]
rgba = np.zeros((DH * S2, DW * S2, 4), dtype=np.uint8)
for i in range(3):
    rgba[..., i] = np.interp(a, [st[0] for st in stops], [st[1][i] for st in stops]).astype(np.uint8)
rgba[..., 3] = (np.clip(a * 1.5, 0, 1) * 220).astype(np.uint8)
Image.fromarray(rgba, 'RGBA').save(os.path.join(OUT, 'assets', 'density.png'))
ASSETS['density.png'] = True
save_asset('dens-base.svg', basemap_svg(dv, labels=False))
gdv = cluster(dv, REPORTS, 34)


def layer_opt(label, inner, on):
    bd = '2px solid #24493E' if on else '1px solid #D5D9D2'
    return (f'<button type="button" aria-pressed="{"true" if on else "false"}" style="flex:1;border:0;background:transparent;padding:0;text-align:left">'
            f'<div style="position:relative;height:96px;border-radius:10px;overflow:hidden;outline:{bd};outline-offset:{"1px" if on else "0"}">'
            f'<img src="{A("dens-base.svg")}" alt="" style="position:absolute;left:-60px;top:-40px;width:{DW}px;height:{DH}px">{inner}</div>'
            f'<span style="display:block;margin-top:6px;font-size:14px;font-weight:{"700" if on else "500"};color:#1E2723">{label}</span></button>')


mini = ''.join(cluster_html(dict(g, x=g['x'] - 60, y=g['y'] - 40, size=max(24, g['size'] - 10))) for g in gdv if g['n'] > 1)
layers = (f'<div style="width:330px;background:#fff;border-radius:16px;padding:16px;box-shadow:0 8px 28px rgba(22,48,42,.18),0 0 0 1px rgba(22,48,42,.06)">'
          f'<h3 style="margin:0 0 12px;font-size:15px;font-weight:700;color:#16302A">Show reports as</h3>'
          f'<div style="display:flex;gap:12px;margin-bottom:16px">{layer_opt("Pins & groups", mini, True)}'
          f'{layer_opt("Density", f"""<img src="{A("density.png")}" alt="" style="position:absolute;left:-60px;top:-40px;width:{DW}px;height:{DH}px">""", False)}</div>'
          f'<h3 style="margin:0 0 8px;font-size:15px;font-weight:700;color:#16302A">Map style</h3>{seg(["Light", "Dark", "Terrain"], "Light", full=True)}'
          f'<p style="margin:12px 0 0;font-size:12.5px;line-height:1.4;color:#5B6660">Density shades report counts for the current filters. It is not a measure of risk or likelihood.</p></div>')

key_big = (f'<div style="width:300px;background:#fff;border-radius:16px;padding:16px;box-shadow:0 8px 28px rgba(22,48,42,.18),0 0 0 1px rgba(22,48,42,.06)">'
           f'<div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:6px"><h3 style="margin:0;font-size:15px;font-weight:700;color:#16302A">Map key</h3>'
           f'<button type="button" aria-label="Hide map key" style="width:28px;height:28px;border:0;background:transparent;color:#5B6660;display:flex;align-items:center;justify-content:center">{icon("x", 16)}</button></div>'
           + ''.join(f'<div style="display:flex;align-items:center;gap:10px;padding:6px 0;font-size:14px;color:#2D3732">{a}<span>{b}</span></div>' for a, b in key_rows)
           + f'<p style="margin:8px 0 0;padding-top:10px;border-top:1px solid #EDEBE4;font-size:12.5px;line-height:1.4;color:#5B6660">Shown on first visit, then tucked behind the (i) button. Counts are reports, not verified encounters.</p></div>')

tiers = [(32, 7, 71, '2–9'), (40, 48, 44, '10–99'), (50, 612, 52, '100–999'), (60, 1937, 49, '1,000+')]
tier_html = ''.join(
    f'<div style="display:flex;flex-direction:column;align-items:center;gap:10px;width:96px">'
    f'<div style="position:relative;width:64px;height:64px">{cluster_html(dict(x=32, y=32, n=n, a=round(n * p / 100), size=s))}</div>'
    f'<span style="font-size:14px;font-weight:700;color:#16302A">{lab}</span><span class="num" style="font-size:12.5px;color:#5B6660;margin-top:-8px">{s} px</span></div>'
    for s, n, p, lab in tiers)
dark_tiers = ''.join(f'<div style="position:relative;width:64px;height:64px">{cluster_html(dict(x=32, y=32, n=n, a=round(n * p / 100), size=s), dark=True)}</div>' for s, n, p, lab in tiers)
ring_demo = ''.join(
    f'<div style="display:flex;flex-direction:column;align-items:center;gap:8px"><div style="position:relative;width:44px;height:44px">{cluster_html(dict(x=22, y=22, n=40, a=a, size=40))}</div>'
    f'<span style="font-size:12.5px;color:#5B6660">{lab}</span></div>' for a, lab in [(36, 'Mostly A'), (20, 'Even mix'), (4, 'Mostly B')])
clusters_row = (f'<div style="display:grid;grid-template-columns:minmax(0,1.25fr) minmax(0,1fr) minmax(0,1fr);gap:24px">'
                + card(f'<h3 style="margin:0 0 16px;font-size:15px;font-weight:700;color:#16302A">Four sizes, never more</h3>'
                       f'<div style="display:flex;justify-content:space-between;background:#EFEEE7;border-radius:12px;padding:18px 12px 14px">{tier_html}</div>'
                       f'<div style="display:flex;justify-content:space-between;background:#1B2521;border-radius:12px;padding:14px 28px;margin-top:10px">{dark_tiers}</div>', pad=20)
                + card(f'<h3 style="margin:0 0 16px;font-size:15px;font-weight:700;color:#16302A">The ring is the class mix</h3>'
                       f'<div style="display:flex;justify-content:space-around;background:#EFEEE7;border-radius:12px;padding:18px 8px">{ring_demo}</div>'
                       f'<p style="margin:14px 0 0;font-size:14px;line-height:1.5;color:#2D3732">Dark arc = Class A share, light arc = Class B. Class C counts toward the number but is rare (39 reports), so it gets no arc.</p>', pad=20)
                + card(f'<h3 style="margin:0 0 10px;font-size:15px;font-weight:700;color:#16302A">Rules</h3>'
                       + ''.join(f'<p style="margin:0 0 10px;font-size:14px;line-height:1.5;color:#2D3732;display:flex;gap:8px">{icon("check", 18, "#24493E")}<span>{t}</span></p>' for t in [
                           'The number is reports in the group. Never a score, risk or “hotness”.',
                           'Click or tap zooms in until the group splits.',
                           'Filters run first, then grouping. Counts always add up to the result total.',
                           'No red-to-green scales and no pulsing animation.']), pad=20)
                + '</div>')

pin_cards = ''.join([
    pin_card([('pin-a.svg', 64, 88)], 'Class A', 'Direct sighting. Solid forest fill, white footprint.'),
    pin_card([('pin-b.svg', 64, 88)], 'Class B', 'Heard, found tracks or a distant view. Outline only.'),
    pin_card([('pin-c.svg', 64, 88)], 'Class C', 'Second-hand account. Dashed grey outline.'),
    pin_card([('pin-a-old.svg', 52, 72), ('pin-b-old.svg', 52, 72)], 'Older than 10 years', 'Same shapes, faded. Era split follows the time filter.'),
    pin_card([('pin-a-fresh.svg', 64, 88)], 'Last 12 months', 'Small rust dot. A factual date label, never animated.'),
    pin_card([('pin-sel.svg', 72, 95)], 'Selected', 'Gold rim, drawn above everything else, keeps its label.'),
    pin_card([('pin-stack.svg', 64, 88)], 'Same exact point', 'Several reports share one coordinate. Opens a list.'),
    pin_card([('pin-a-dark.svg', 52, 72), ('pin-b-dark.svg', 52, 72)], 'On the dark map', 'Fills flip so the class shapes still read at night.', dark=True),
])

PINS_H = 2750
pins_body = f'''<div style="padding:56px 64px 64px;display:flex;flex-direction:column;gap:48px">
<header style="display:flex;align-items:flex-end;justify-content:space-between;gap:40px">
<div><p style="margin:0 0 8px;font-size:13px;font-weight:700;letter-spacing:1.2px;text-transform:uppercase;color:#5B6660">Mapping Sasquatch · redesign proposal</p>
<h1 style="margin:0;font-family:Rufina,serif;font-size:46px;line-height:1.1;color:#16302A">Pins, groups and the map key</h1>
<p style="margin:12px 0 0;font-size:18px;line-height:1.5;color:#2D3732;max-width:780px">Every marker answers three questions at a glance: how many reports, what kind (BFRO class) and how old. Shape and fill carry the meaning, so it still reads without colour. Gold only ever means “you selected this.”</p></div>
<img src="{A('mark.svg')}" alt="Footprint pin mark" style="width:72px;height:99px;flex:none">
</header>
<section>{sec_title('Report pins', 'The footprint pin from the current site, redrawn as clean vector shapes that hold up at 32 px.')}
<div style="display:grid;grid-template-columns:repeat(8,minmax(0,1fr));gap:14px">{pin_cards}</div></section>
<section>{sec_title('Groups (clusters)', 'Nearby reports merge into a numbered circle. Every mapped report stays reachable; no more 100-per-state cap.')}{clusters_row}</section>
<section>{sec_title('What you see at each zoom', 'Real BFRO positions, grouped the way the live map would group them.')}{zoom_row}</section>
<section>{sec_title('Light and dark map', 'Same area near Leavenworth, WA, same reports.')}{light_dark}</section>
<section>{sec_title('On-map details')}{pops}</section>
<section>{sec_title('Map key and layers', 'The key teaches the pins on first visit. Layers keep the map simple: two ways to show reports, three map styles.')}
<div style="display:flex;gap:32px;align-items:flex-start">{key_big}{layers}</div></section>
</div>'''
BOARDS['Pins-and-markers.dc.html'] = ('Pins, groups and map key', 1440, PINS_H, pins_body)

# ================================================================ FOUNDATIONS
swatches = [('#16302A', 'Forest 900', 'Headings, brand, dark UI'), ('#24493E', 'Forest 700', 'Class A, primary buttons'),
            ('#A9C4B5', 'Sage 300', 'Class B arc, quiet fills'), ('#E3ECE6', 'Sage 50', 'Active chips, selected rows'),
            ('#F2B33D', 'Gold', 'Selection only'), ('#C2562E', 'Rust', 'Last 12 months dot'),
            ('#1E2723', 'Ink', 'Body text'), ('#5B6660', 'Muted', 'Meta text (5.8:1 on white)'),
            ('#FBFAF6', 'Paper', 'Panels, header'), ('#EFEEE7', 'Land', 'Map land'), ('#C9D9DF', 'Water', 'Map water'),
            ('#1B2521', 'Night land', 'Dark map')]
sw_html = ''.join(
    f'<div style="border:1px solid #E2DFD6;border-radius:14px;overflow:hidden;background:#fff">'
    f'<div style="height:72px;background:{hx};{"border-bottom:1px solid #E2DFD6" if hx in ("#FBFAF6", "#EFEEE7", "#E3ECE6") else ""}"></div>'
    f'<div style="padding:10px 12px"><div style="font-size:14px;font-weight:700;color:#16302A">{nm}</div>'
    f'<div class="num" style="font-size:12.5px;color:#5B6660">{hx}</div><div style="font-size:12.5px;color:#2D3732;margin-top:2px">{role}</div></div></div>'
    for hx, nm, role in swatches)

type_rows = [
    ("font-family:Rufina,serif;font-size:44px;font-weight:700;line-height:1.1", 'Rufina 700 · 44', 'Page titles'),
    ("font-family:Rufina,serif;font-size:24px;font-weight:700;line-height:1.22", 'Rufina 700 · 24', 'Report titles, panel headings'),
    ("font-family:Rufina,serif;font-size:17px;line-height:1.5", 'Rufina 400 · 17', 'Witness quotes and long reading'),
    ("font-size:30px;font-weight:700;letter-spacing:-.3px", 'Source Sans 3 700 · 30', 'Counts (tabular figures)'),
    ("font-size:16px;font-weight:400;line-height:1.5", 'Source Sans 3 400 · 16', 'Body and controls'),
    ("font-size:13px;font-weight:700;letter-spacing:.7px;text-transform:uppercase", 'Source Sans 3 700 · 13', 'Group labels'),
    ("font-size:13px;color:#5B6660", 'Source Sans 3 400 · 13', 'Meta: dates, places, sources'),
]
samples = ['Mapping Sasquatch', 'Two campers observe a bigfoot along Wenatchee River', '“I was out camping with a buddy at the Wenatchee River…”',
           '5,541 reports', 'Search a place, county or report #', 'Sources & collections', 'Jun 26, 2025 · Plain, WA · Chelan Co.']
type_html = ''.join(
    f'<div style="display:grid;grid-template-columns:200px 1fr;gap:20px;align-items:baseline;padding:12px 0;border-bottom:1px solid #EDEBE4">'
    f'<div><div style="font-size:13px;font-weight:700;color:#16302A">{lab}</div><div style="font-size:12.5px;color:#5B6660">{use}</div></div>'
    f'<div class="num" style="{st};color:#1E2723">{s}</div></div>' for (st, lab, use), s in zip(type_rows, samples))


def comp(label, inner):
    return (f'<div style="display:flex;flex-direction:column;gap:10px"><span style="font-size:12.5px;font-weight:700;letter-spacing:.6px;text-transform:uppercase;color:#5B6660">{label}</span>{inner}</div>')


btns = (f'<div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">'
        f'<button type="button" style="height:44px;padding:0 18px;border-radius:12px;border:0;background:#24493E;color:#fff;font-size:15px;font-weight:700">Show 64 reports</button>'
        f'<button type="button" style="height:44px;padding:0 16px;border-radius:12px;border:1px solid #C9D1CA;background:#fff;color:#1E2723;font-size:15px;font-weight:600;display:inline-flex;align-items:center;gap:6px">BFRO page{icon("ext", 16)}</button>'
        f'<button type="button" style="height:44px;padding:0 10px;border:0;background:transparent;color:#24493E;font-size:15px;font-weight:600">Reset all</button></div>')
chips_demo = (f'<div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">{chip("All classes")}{chip("Class A, B", active=True)}'
              f'{chip("Filters", ico="sliders", caret=False)}{removable("Washington")}</div>')
toggles = (f'<div style="display:flex;gap:24px;align-items:center;flex-wrap:wrap">'
           f'<label style="display:flex;align-items:center;gap:10px;font-size:15px"><input class="sw" type="checkbox" checked>On</label>'
           f'<label style="display:flex;align-items:center;gap:10px;font-size:15px"><input class="sw" type="checkbox">Off</label>'
           f'<label style="display:flex;align-items:center;gap:10px;font-size:15px"><input class="ck" type="checkbox" checked>Checked</label>'
           f'<label style="display:flex;align-items:center;gap:10px;font-size:15px"><input class="ck" type="checkbox">Unchecked</label></div>')
badges = (f'<div style="display:flex;gap:18px;align-items:center">'
          + ''.join(f'<span style="display:inline-flex;align-items:center;gap:8px;font-size:14px;font-weight:600;color:#1E2723">{badge(c)}{CLASS_LABEL[c]}</span>' for c in 'ABC') + '</div>')
mapctl = (f'<div style="display:flex;gap:10px;align-items:flex-start;background:#EFEEE7;border-radius:12px;padding:12px">{map_btn("layers", "Map layers")}{map_btn("info", "Map key")}{map_btn("locate", "Show my location")}{zoom_ctl()}</div>')
sample_row = newest(REPORTS, 3)[2]
found_body = f'''<div style="padding:56px 64px 64px;display:flex;flex-direction:column;gap:44px">
<header><p style="margin:0 0 8px;font-size:13px;font-weight:700;letter-spacing:1.2px;text-transform:uppercase;color:#5B6660">Mapping Sasquatch · redesign proposal</p>
<h1 style="margin:0;font-family:Rufina,serif;font-size:46px;line-height:1.1;color:#16302A">Foundations</h1>
<p style="margin:12px 0 0;font-size:18px;line-height:1.5;color:#2D3732;max-width:820px">A quiet field-guide palette built from the current site’s forest greens, so the map and the pins do the talking. Rufina and Raleway were declared before but never applied (the UI fell back to Roboto). This keeps Rufina for reading and swaps Raleway for Source Sans 3, whose figures line up in counts.</p></header>
<section>{sec_title('Colour')}<div style="display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:14px">{sw_html}</div></section>
<section style="display:grid;grid-template-columns:minmax(0,1.15fr) minmax(0,1fr);gap:48px">
<div>{sec_title('Type')}<div style="border-top:1px solid #EDEBE4">{type_html}</div></div>
<div>{sec_title('Components')}<div style="display:flex;flex-direction:column;gap:22px">
{comp('Search', search_box('Search a place, county or report #'))}
{comp('Filter chips', chips_demo)}
{comp('Time presets', seg(['All time', 'Last 12 months', 'Last 10 years', 'Older'], 'All time'))}
{comp('Buttons', btns)}
{comp('Switches and checkboxes', toggles)}
{comp('BFRO class badges', badges)}
{comp('Report row', '<div style="border:1px solid #E2DFD6;border-radius:12px;overflow:hidden">' + row(sample_row) + '</div>')}
{comp('Map controls', mapctl)}
</div></div></section>
</div>'''
BOARDS['Foundations.dc.html'] = ('Foundations', 1440, 1590, found_body)
