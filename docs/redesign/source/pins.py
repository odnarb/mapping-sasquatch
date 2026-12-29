"""Pin and marker SVG assets."""

FOREST = '#24493E'
FOREST_D = '#16302A'
SAGE = '#A9C4B5'
GOLD = '#F2B33D'
GOLD_D = '#6B4A0E'
RUST = '#C2562E'

# footprint glyph drawn in a 24 x 24 box
TOES = [(17.9, 4.9, 2.6), (13.9, 3.4, 2.0), (10.4, 3.7, 1.7), (7.5, 5.0, 1.45), (5.3, 7.1, 1.2)]
SOLE = ('M7.6 10.2 C9.8 8.4 16.6 8.3 19.2 10.4 C20.3 13.6 18.4 16.4 17.2 19.0 '
        'C16.3 21.3 14.6 22.8 12.6 22.6 C10.6 22.4 9.3 21.0 9.1 18.8 C8.9 16.4 6.7 13.4 7.6 10.2 Z')


def foot(fill, tx, ty, s):
    toes = ''.join(f'<circle cx="{x}" cy="{y}" r="{r}"/>' for x, y, r in TOES)
    return f'<g transform="translate({tx} {ty}) scale({s})" fill="{fill}"><path d="{SOLE}"/>{toes}</g>'


PIN = 'M16 40.5 C13.2 35.6 3 27.2 3 16 A13 13 0 0 1 29 16 C29 27.2 18.8 35.6 16 40.5 Z'
SHADOW = '<ellipse cx="16" cy="40.6" rx="4.6" ry="1.5" fill="#000" fill-opacity=".2"/>'


def pin(fill, stroke, sw, footfill, dash=None, extra='', w=32, h=44, sel=False):
    d = f' stroke-dasharray="{dash}"' if dash else ''
    rim = ''
    if sel:
        rim = (f'<path d="{PIN}" fill="none" stroke="{GOLD_D}" stroke-width="8.5" stroke-linejoin="round"/>'
               f'<path d="{PIN}" fill="none" stroke="{GOLD}" stroke-width="5.6" stroke-linejoin="round"/>')
    pad = 5 if sel else 1
    vb = f'{-pad} {-pad} {32 + 2 * pad} {44 + 2 * pad}'
    body = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="{vb}">{SHADOW}{rim}'
            f'<path d="{PIN}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d} stroke-linejoin="round"/>'
            f'{foot(footfill, 7.14, 7.0, 0.72)}{extra}</svg>')
    return body


FRESH_DOT = f'<circle cx="26.5" cy="5.5" r="4.6" fill="{RUST}" stroke="#fff" stroke-width="2"/>'
STACK = ('<circle cx="27" cy="5" r="6.6" fill="#16302A" stroke="#fff" stroke-width="2"/>'
         '<text x="27" y="8.6" font-family="Arial, Helvetica, sans-serif" font-size="10" font-weight="700" '
         'fill="#fff" text-anchor="middle">3</text>')


def all_pins():
    return {
        'pin-a.svg': pin(FOREST, '#FFFFFF', 2, '#FFFFFF'),
        'pin-b.svg': pin('#FFFFFF', FOREST, 2.4, FOREST),
        'pin-c.svg': pin('#FFFFFF', '#66706B', 2.2, '#66706B', dash='3.2 2.4'),
        'pin-a-old.svg': pin('#8AA79A', '#FFFFFF', 2, '#FFFFFF'),
        'pin-b-old.svg': pin('#FFFFFF', '#95ADA2', 2.2, '#95ADA2'),
        'pin-a-fresh.svg': pin(FOREST, '#FFFFFF', 2, '#FFFFFF', extra=FRESH_DOT),
        'pin-b-fresh.svg': pin('#FFFFFF', FOREST, 2.4, FOREST, extra=FRESH_DOT),
        'pin-sel.svg': pin(FOREST, FOREST_D, 1, '#FFFFFF', sel=True, w=44, h=58),
        'pin-stack.svg': pin(FOREST, '#FFFFFF', 2, '#FFFFFF', extra=STACK),
        'pin-a-dark.svg': pin('#CFE5D6', '#0F1714', 2, '#16302A'),
        'pin-b-dark.svg': pin('#17241F', '#CFE5D6', 2.4, '#CFE5D6'),
        'pin-a-old-dark.svg': pin('#6F887D', '#0F1714', 2, '#17241F'),
        'pin-sel-dark.svg': pin('#CFE5D6', '#0F1714', 1, '#16302A', sel=True, w=44, h=58),
        'mark.svg': (f'<svg xmlns="http://www.w3.org/2000/svg" width="32" height="44" viewBox="2 2 28 40">'
                     f'<path d="{PIN}" fill="{FOREST}"/>{foot("#F3F1EA", 7.14, 7.0, 0.72)}</svg>'),
    }


def pin_kind(r, age, cls):
    if cls == 'C':
        return 'pin-c.svg'
    if age == 'fresh':
        return f'pin-{cls.lower()}-fresh.svg'
    if age == 'old':
        return f'pin-{cls.lower()}-old.svg'
    return f'pin-{cls.lower()}.svg'
