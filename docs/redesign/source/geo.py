"""Geometry, data and basemap helpers for the Mapping Sasquatch redesign mockups."""
import json, math, collections, datetime, os

# Repo root: this file lives in docs/redesign/source/
PROJ = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
INDEX = json.load(open(PROJ + '/public/bfro-reviewed/index.json', encoding='utf-8'))
REPORTS = INDEX['reports']
STATES = json.load(open(PROJ + '/data/US-States-Polygons-Map.json'))
TODAY = '2026-12-11'
LAST12 = '2025-12-11'
LAST10 = '2016-12-11'


def detail(rid):
    return json.load(open(f'{PROJ}/public/bfro-reviewed/reports/{rid}.json', encoding='utf-8'))


def clean_title(t):
    import re
    t = re.sub(r'^BFRO Report \d+:\s*', '', t).strip()
    t = re.sub(r'^(RECENT|YESTERDAY[^:]*|[A-Z][A-Z ]+ CLUSTER|[A-Z][A-Z ]+ AREA)\s*:\s*', '', t).strip()
    return t[:1].upper() + t[1:]


MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']


def nice_date(r):
    d = r['reported_date']
    v = d.get('value')
    if d.get('precision') == 'multiple_incidents':
        return 'Multiple incidents'
    if not v:
        return 'Date unclear'
    parts = v.split('-')
    if len(parts) == 3:
        return f"{MONTHS[int(parts[1]) - 1]} {int(parts[2])}, {parts[0]}"
    if len(parts) == 2:
        return f"{MONTHS[int(parts[1]) - 1]} {parts[0]}"
    return f"{parts[0]} (year only)"


def place(r):
    town = (r.get('nearest_town') or '').strip()
    if '[' in town or len(town) > 28:
        town = ''
    for full in ('Idaho', 'Washington', 'Oregon', 'California', 'Texas'):
        town = town.replace(' ' + full, '')
    county = (r.get('county') or '').replace(' County', ' Co.')
    st = r.get('region') or ''
    if town and not town.endswith(st):
        town = f"{town}, {st}" if len(st) == 2 else town
    return ' · '.join(x for x in [town, county] if x)


def age(r):
    v = r['reported_date'].get('value')
    if not v:
        return 'old'
    if v >= LAST12:
        return 'fresh'
    if v >= LAST10:
        return 'recent'
    return 'old'


def cls(r):
    c = (r.get('classification') or '')[-1:]
    return c if c in 'ABC' else 'B'


# ---------------------------------------------------------------- projection
def merc(lat):
    return math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


def inv_merc(m):
    return math.degrees(2 * math.atan(math.exp(m)) - math.pi / 2)


class View:
    def __init__(self, W, H, clon, clat, ppd, cx=None, cy=None):
        self.W, self.H, self.clon, self.clat, self.ppd = W, H, clon, clat, ppd
        self.cx = W / 2 if cx is None else cx
        self.cy = H / 2 if cy is None else cy
        self.k = ppd * 180 / math.pi

    def xy(self, lon, lat):
        return (self.cx + (lon - self.clon) * self.ppd, self.cy - (merc(lat) - merc(self.clat)) * self.k)

    def lonlat(self, x, y):
        return (self.clon + (x - self.cx) / self.ppd, inv_merc(merc(self.clat) - (y - self.cy) / self.k))

    def inside(self, x, y, m=0):
        return -m <= x <= self.W + m and -m <= y <= self.H + m


def dp(pts, tol):
    if len(pts) < 3:
        return pts
    if math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 1e-6:
        k = max(range(len(pts)), key=lambda i: math.hypot(pts[i][0] - pts[0][0], pts[i][1] - pts[0][1]))
        if 0 < k < len(pts) - 1:
            return dp(pts[:k + 1], tol)[:-1] + dp(pts[k:], tol)
        return pts
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        ax, ay = pts[a]; bx, by = pts[b]
        dx, dy = bx - ax, by - ay
        L = math.hypot(dx, dy) or 1e-9
        best, bi = -1, -1
        for i in range(a + 1, b):
            px, py = pts[i]
            d = abs(dy * px - dx * py + bx * ay - by * ax) / L
            if d > best:
                best, bi = d, i
        if best > tol:
            keep[bi] = True
            stack += [(a, bi), (bi, b)]
    return [p for p, k in zip(pts, keep) if k]


def ring_path(view, ring, tol=0.6, close=True):
    pts = [view.xy(lon, lat) for lon, lat in ring]
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    if max(xs) < -50 or min(xs) > view.W + 50 or max(ys) < -50 or min(ys) > view.H + 50:
        return ''
    pts = dp(pts, tol)
    if len(pts) < 2:
        return ''
    s = 'M' + ' L'.join(f'{x:.1f} {y:.1f}' for x, y in pts)
    return s + ('Z' if close else '')


def state_rings(code):
    coords = STATES[code]
    multi = isinstance(coords[0][0][0], list)
    polys = coords if multi else [coords]
    return [p[0] for p in polys if p]


# ------------------------------------------------- hand-traced neighbour land
CANADA = [(-141, 72), (-141, 60.3), (-135.5, 59.5), (-133, 56.5), (-130.5, 54.8), (-130.2, 54.2), (-129.0, 53.2),
          (-128.5, 52.6), (-128.0, 51.9), (-127.8, 51.35), (-127.3, 50.95), (-126.2, 50.62), (-125.3, 50.42),
          (-124.9, 50.15), (-124.55, 49.85), (-123.95, 49.6), (-123.75, 49.47), (-123.25, 49.35), (-123.2, 49.27),
          (-123.1, 49.05), (-123.05, 48.98), (-122.0, 48.75), (-117, 48.75), (-110, 48.75), (-104, 48.75),
          (-97.5, 48.75), (-95.3, 48.75), (-93.0, 48.4), (-90.0, 47.8), (-89.0, 47.0), (-86.0, 46.4), (-84.5, 46.3),
          (-84.0, 45.5), (-83.0, 44.0), (-82.6, 43.0), (-83.1, 42.3), (-82.6, 41.7), (-81.0, 41.6), (-79.0, 42.6),
          (-79.0, 43.2), (-77.0, 43.4), (-76.2, 44.1), (-75.0, 44.9), (-74.7, 44.97), (-71.5, 44.97), (-70.5, 45.0),
          (-69.0, 45.0), (-67.8, 45.0), (-67.1, 45.05), (-66.9, 45.1), (-66.1, 45.25), (-65.3, 45.5), (-64.75, 45.7),
          (-64.45, 45.8), (-64.6, 45.35), (-65.5, 44.85), (-66.0, 44.4), (-66.15, 43.85), (-65.5, 43.5),
          (-64.9, 43.95), (-64.2, 44.3), (-63.55, 44.55), (-62.5, 44.85), (-61.5, 45.2), (-61.0, 45.35),
          (-60.0, 45.9), (-59.0, 46.0), (-52, 46.6), (-50, 50), (-50, 72)]
VANCOUVER_IS = [(-128.4, 50.8), (-127.85, 50.1), (-127.0, 49.85), (-126.5, 49.5), (-125.9, 49.15), (-125.1, 48.75),
                (-124.65, 48.55), (-123.95, 48.35), (-123.4, 48.3), (-123.3, 48.45), (-123.45, 48.68),
                (-123.95, 49.17), (-124.45, 49.35), (-124.95, 49.7), (-125.25, 50.0), (-126.0, 50.35),
                (-127.4, 50.6)]
MEXICO = [(-117.12, 32.53), (-117.0, 32.9), (-114.7, 32.9), (-111, 31.6), (-108.2, 31.6), (-106.5, 32.0),
          (-104.0, 30.5), (-102.5, 30.2), (-100.5, 29.9), (-99.0, 27.8), (-97.6, 26.3), (-97.15, 25.95),
          (-97.45, 24.5), (-97.75, 22.5), (-97.3, 21.0), (-96.1, 19.2), (-94.5, 18.15), (-92.5, 18.6),
          (-90.5, 19.85), (-90.35, 21.0), (-89.6, 21.3), (-87.0, 21.55), (-87.5, 20.0), (-88.3, 18.4), (-92, 14.5),
          (-100, 16.8), (-105.3, 19.8), (-105.7, 20.6), (-105.3, 21.6), (-106.4, 23.2), (-107.9, 24.8),
          (-109.4, 25.7), (-110.0, 27.1), (-110.9, 27.9), (-112.2, 29.9), (-113.1, 31.3), (-114.6, 31.75),
          (-114.65, 31.0), (-113.6, 29.3), (-112.27, 27.34), (-111.35, 26.0), (-110.3, 24.15), (-109.9, 22.88),
          (-110.2, 23.45), (-112.1, 24.6), (-112.1, 25.9), (-113.2, 26.7), (-114.05, 27.97), (-115.1, 27.85),
          (-114.6, 28.6), (-115.7, 30.05), (-115.95, 30.5), (-116.62, 31.85)]
CUBA = [(-84.95, 21.85), (-83.2, 22.95), (-82.35, 23.15), (-81.55, 23.05), (-81.2, 23.2), (-80.0, 22.95),
        (-78.3, 22.45), (-77.2, 21.75), (-75.7, 21.15), (-74.15, 20.25), (-75.6, 19.9), (-77.7, 19.85),
        (-77.4, 20.5), (-78.5, 21.55), (-80.45, 22.05), (-81.6, 22.2), (-82.6, 22.6), (-83.9, 22.2)]
BAHAMAS = [[(-79.0, 26.7), (-77.9, 26.75), (-77.9, 26.6), (-78.9, 26.5)],
           [(-77.2, 27.0), (-76.95, 26.3), (-77.2, 25.9), (-77.4, 26.5)],
           [(-78.3, 25.2), (-77.6, 24.7), (-77.7, 24.1), (-78.2, 24.3)]]
MANITOULIN = [(-83.5, 45.95), (-82.5, 46.02), (-81.75, 45.95), (-81.7, 45.75), (-82.3, 45.62), (-83.2, 45.75)]
WATER = {
    'superior': [(-92.15, 46.72), (-91.5, 47.05), (-90.6, 47.6), (-89.6, 48.0), (-89.25, 48.38), (-88.3, 48.7),
                 (-87.5, 48.83), (-86.38, 48.72), (-85.85, 48.2), (-84.9, 47.95), (-84.75, 47.4), (-84.6, 46.95),
                 (-84.4, 46.55), (-84.8, 46.4), (-86.5, 46.3), (-88.0, 46.3), (-89.5, 46.4), (-91.0, 46.3),
                 (-92.2, 46.6)],
    'michigan': [(-88.1, 41.5), (-86.6, 41.5), (-86.0, 42.5), (-86.2, 43.5), (-86.7, 44.3), (-85.4, 45.2),
                 (-84.6, 45.9), (-85.8, 46.15), (-87.2, 46.0), (-88.3, 44.6), (-88.2, 43.0)],
    'huron': [(-84.5, 46.4), (-83.9, 46.25), (-83.0, 46.2), (-82.0, 46.15), (-81.2, 46.05), (-80.6, 45.95),
              (-80.35, 45.5), (-80.05, 45.25), (-79.85, 44.8), (-80.15, 44.5), (-80.95, 44.6), (-81.25, 44.98),
              (-81.6, 45.22), (-81.65, 45.27), (-81.72, 45.2), (-81.5, 44.95), (-81.3, 44.65), (-81.38, 44.5),
              (-81.65, 44.18), (-81.73, 43.75), (-81.75, 43.3), (-82.4, 42.98), (-83.0, 43.4), (-84.2, 44.5),
              (-84.5, 45.4), (-84.8, 45.8)],
    'erie': [(-83.1, 42.05), (-82.5, 41.9), (-81.9, 42.25), (-81.2, 42.65), (-80.45, 42.58), (-80.05, 42.55),
             (-79.25, 42.87), (-78.9, 42.9), (-79.8, 42.2), (-80.5, 41.9), (-81.7, 41.45), (-82.7, 41.4),
             (-83.5, 41.65)],
    'ontario': [(-79.8, 43.25), (-79.4, 43.62), (-78.85, 43.85), (-78.2, 43.95), (-77.5, 43.9), (-77.15, 43.85),
                (-76.9, 43.95), (-76.5, 44.22), (-76.2, 44.15), (-76.2, 43.5), (-77.6, 43.2), (-79.05, 43.2)],
    'gulf_stl': [(-71.2, 46.83), (-70.6, 47.12), (-69.72, 48.14), (-69.08, 48.74), (-68.15, 49.22), (-67.6, 49.32),
                 (-66.38, 50.2), (-64.0, 50.25), (-61.5, 50.2), (-59.5, 50.5), (-57.2, 51.45), (-57.0, 50.6),
                 (-58.6, 48.6), (-59.3, 47.6), (-60.4, 47.05), (-61.45, 46.6), (-61.5, 45.7), (-62.6, 45.65),
                 (-63.8, 45.85), (-64.5, 46.2), (-64.85, 46.75), (-64.8, 47.75), (-65.65, 47.62), (-66.37, 48.06),
                 (-66.1, 48.1), (-65.25, 48.03), (-64.2, 48.52), (-64.17, 48.9), (-65.4, 49.25), (-66.5, 49.13),
                 (-67.53, 48.85), (-68.52, 48.45), (-69.53, 47.83), (-70.55, 46.98), (-71.17, 46.8)],
    'puget': [(-122.75, 48.17), (-122.62, 48.05), (-122.52, 47.92), (-122.40, 47.80), (-122.40, 47.62),
              (-122.36, 47.52), (-122.40, 47.40), (-122.43, 47.28), (-122.55, 47.27), (-122.58, 47.33),
              (-122.52, 47.45), (-122.50, 47.58), (-122.55, 47.75), (-122.62, 47.88), (-122.72, 47.98),
              (-122.8, 48.1)],
    'possession': [(-122.52, 47.92), (-122.30, 47.95), (-122.22, 48.02), (-122.38, 48.10), (-122.50, 48.15),
                   (-122.55, 48.05)],
    'southsound': [(-122.55, 47.27), (-122.7, 47.16), (-122.9, 47.08), (-122.95, 47.12), (-122.8, 47.22),
                   (-122.62, 47.32)],
    'georgia': [(-123.05, 48.95), (-123.25, 49.3), (-123.85, 49.5), (-124.6, 49.85), (-125.3, 50.15),
                (-125.35, 50.05), (-124.95, 49.65), (-124.45, 49.33), (-123.9, 49.12), (-123.55, 48.85),
                (-123.3, 48.65), (-123.1, 48.7)],
}
RIVERS = {
    'stlawrence': [(-76.5, 44.2), (-75.7, 44.6), (-74.7, 45.0), (-73.55, 45.5), (-72.55, 46.35), (-71.2, 46.81)],
    'columbia': [(-118.0, 49.0), (-118.2, 48.6), (-118.98, 47.95), (-119.67, 48.0), (-119.98, 47.8), (-120.31, 47.42),
                 (-119.99, 46.95), (-119.9, 46.64), (-119.1, 46.23), (-118.93, 46.06), (-119.35, 45.92),
                 (-120.5, 45.7), (-121.18, 45.6), (-121.52, 45.71), (-121.95, 45.64), (-122.67, 45.62),
                 (-122.95, 46.13), (-123.4, 46.2), (-123.83, 46.19), (-124.05, 46.25)],
    'chelan': [(-120.0, 47.84), (-120.25, 47.95), (-120.45, 48.07), (-120.65, 48.2), (-120.85, 48.32)],
    'hoodcanal': [(-122.62, 47.92), (-122.66, 47.78), (-122.8, 47.62), (-122.98, 47.47), (-123.14, 47.38),
                  (-123.0, 47.36), (-122.83, 47.43)],
    'lakewa': [(-122.27, 47.76), (-122.25, 47.62), (-122.22, 47.5)],
    'snake': [(-117.04, 46.42), (-117.6, 46.6), (-118.2, 46.6), (-118.9, 46.25)],
}
FOREST = [
    [(-122.0, 49.0), (-120.0, 49.0), (-120.15, 48.4), (-120.55, 47.9), (-120.85, 47.5), (-121.0, 47.0), (-121.3, 46.5),
     (-121.4, 46.0), (-121.6, 45.6), (-122.1, 45.6), (-122.15, 46.0), (-121.95, 46.6), (-121.75, 47.1), (-121.6, 47.6),
     (-121.75, 48.1), (-121.95, 48.6)],
    [(-124.0, 48.05), (-123.2, 48.0), (-123.0, 47.6), (-123.3, 47.45), (-123.9, 47.55), (-124.15, 47.8)],
    [(-119.7, 49.0), (-117.1, 49.0), (-117.1, 48.2), (-118.2, 48.0), (-119.0, 48.3)],
    [(-118.3, 46.3), (-117.4, 46.35), (-117.2, 45.95), (-118.2, 45.9)],
    [(-122.3, 45.6), (-121.4, 45.6), (-121.6, 44.2), (-122.3, 44.0)],
    [(-123.9, 46.1), (-123.2, 46.1), (-123.3, 44.5), (-123.95, 44.6)],
    [(-116.9, 49.0), (-114.5, 49.0), (-114.5, 47.0), (-115.5, 46.0), (-116.4, 46.6)],
]
ROADS = {
    'I-5': [(-122.75, 49.0), (-122.48, 48.75), (-122.33, 48.42), (-122.2, 47.98), (-122.32, 47.6), (-122.44, 47.25),
            (-122.9, 47.04), (-122.96, 46.66), (-122.9, 46.14), (-122.67, 45.63), (-122.68, 45.52), (-123.03, 44.94),
            (-123.09, 44.05)],
    'I-90': [(-122.32, 47.6), (-121.78, 47.5), (-121.41, 47.42), (-120.94, 47.2), (-120.55, 47.0), (-119.98, 46.95),
             (-119.28, 47.13), (-118.38, 47.13), (-117.42, 47.66), (-116.78, 47.68), (-115.9, 47.45)],
    'US-2': [(-122.2, 47.98), (-121.7, 47.86), (-121.09, 47.75), (-120.66, 47.6), (-120.31, 47.42), (-119.9, 47.6),
             (-118.7, 47.65), (-117.42, 47.66)],
    'US-97': [(-119.45, 49.0), (-119.6, 48.4), (-119.95, 47.85), (-120.31, 47.42), (-120.55, 47.0), (-120.5, 46.6)],
    'I-82': [(-120.55, 47.0), (-120.5, 46.6), (-120.0, 46.3), (-119.2, 46.23), (-119.3, 45.9)],
    'US-101': [(-122.9, 47.04), (-123.1, 47.21), (-123.0, 47.6), (-122.9, 47.9), (-123.43, 48.12), (-124.0, 48.07),
               (-124.38, 47.95), (-124.25, 47.3), (-123.82, 46.98), (-123.85, 46.6), (-123.9, 46.18)],
    'SR-20': [(-122.33, 48.42), (-121.6, 48.53), (-121.0, 48.6), (-120.65, 48.52), (-120.1, 48.4), (-119.6, 48.4)],
    'US-12': [(-122.96, 46.66), (-122.3, 46.6), (-121.67, 46.61), (-121.2, 46.65), (-120.5, 46.6)],
}
CITIES = [('Seattle', -122.33, 47.61, 1), ('Spokane', -117.43, 47.66, 1), ('Portland', -122.68, 45.52, 1),
          ('Tacoma', -122.44, 47.25, 2), ('Everett', -122.2, 47.98, 2), ('Olympia', -122.9, 47.04, 2),
          ('Bellingham', -122.48, 48.75, 2), ('Yakima', -120.51, 46.6, 2), ('Wenatchee', -120.31, 47.42, 2),
          ('Ellensburg', -120.55, 47.0, 3), ('Leavenworth', -120.66, 47.6, 3), ('Chelan', -120.02, 47.84, 3),
          ('Moses Lake', -119.28, 47.13, 3), ('Forks', -124.38, 47.95, 3), ('Port Angeles', -123.43, 48.12, 3),
          ('Cle Elum', -120.94, 47.2, 3), ('Centralia', -122.95, 46.72, 3), ('Kennewick', -119.14, 46.21, 2),
          ('Aberdeen', -123.82, 46.98, 3), ('Vancouver', -123.1, 49.26, 1), ('Victoria', -123.37, 48.43, 2),
          ('Plain', -120.65, 47.76, 4), ('Omak', -119.53, 48.41, 3), ('Coeur d\u2019Alene', -116.78, 47.68, 3),
          ('Mount Vernon', -122.33, 48.42, 3), ('Packwood', -121.67, 46.61, 4)]
PEAKS = [('Mt. Rainier', -121.76, 46.853), ('Mt. Baker', -121.814, 48.777), ('Glacier Peak', -121.114, 48.112),
         ('Mt. St. Helens', -122.18, 46.19), ('Mt. Adams', -121.49, 46.2), ('Mt. Olympus', -123.71, 47.80),
         ('Mt. Stuart', -120.9, 47.475)]
NAT_CITIES = [('Seattle', -122.33, 47.61), ('Portland', -122.68, 45.52), ('San Francisco', -122.42, 37.77),
              ('Los Angeles', -118.24, 34.05), ('Denver', -104.99, 39.74), ('Dallas', -96.8, 32.78),
              ('Chicago', -87.63, 41.88), ('Atlanta', -84.39, 33.75), ('New York', -74.0, 40.71),
              ('Miami', -80.19, 25.76), ('Minneapolis', -93.27, 44.98), ('Houston', -95.37, 29.76)]

LIGHT = dict(water='#C9D9DF', land='#EFEEE7', border='#CBCCC2', forest='#DDE6D6', road='#FFFFFF', casing='#D9D3C3',
             label='#5E655F', state='#A3A89E', peak='#98A196', waterlabel='#7E99A3', city='#6F7670')
DARK = dict(water='#0E181C', land='#1B2521', border='#33403A', forest='#1E2B24', road='#34413B', casing='#141C19',
            label='#94A19A', state='#58665F', peak='#5D6B64', waterlabel='#3E5862', city='#8D9A93')


def basemap_svg(view, theme='light', detail_level='state', labels=True):
    c = LIGHT if theme == 'light' else DARK
    W, H = view.W, view.H
    tol = 0.7
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
           f'<rect width="{W}" height="{H}" fill="{c["water"]}"/>']
    land = []
    for poly in [CANADA, VANCOUVER_IS, MEXICO, CUBA] + BAHAMAS:
        p = ring_path(view, poly, tol)
        if p:
            land.append(p)
    out.append(f'<path d="{" ".join(land)}" fill="{c["land"]}"/>')
    TOP = ('puget', 'possession', 'southsound')
    water = [ring_path(view, poly, tol) for k, poly in WATER.items() if k not in TOP]
    out.append(f'<path d="{" ".join(w for w in water if w)}" fill="{c["water"]}"/>')
    mp = ring_path(view, MANITOULIN, tol)
    if mp:
        out.append(f'<path d="{mp}" fill="{c["land"]}"/>')
    us = []
    for code in STATES:
        for ring in state_rings(code):
            p = ring_path(view, ring, tol)
            if p:
                us.append(p)
    out.append(f'<path d="{" ".join(us)}" fill="{c["land"]}" stroke="{c["border"]}" stroke-width="1" stroke-linejoin="round"/>')
    top = [ring_path(view, WATER[k], tol) for k in TOP]
    top = [t for t in top if t]
    if top:
        out.append(f'<path d="{" ".join(top)}" fill="{c["water"]}"/>')
    zoomed = view.ppd > 60
    if zoomed:
        fo = [ring_path(view, f, 1.0) for f in FOREST]
        out.append(f'<path d="{" ".join(x for x in fo if x)}" fill="{c["forest"]}"/>')
        # redraw state borders over the tint
        out.append(f'<path d="{" ".join(us)}" fill="none" stroke="{c["border"]}" stroke-width="1.2" stroke-dasharray="5 3"/>')
    rw = 1.5 if view.ppd < 20 else (2 if view.ppd < 100 else 4)
    for name, pts in RIVERS.items():
        if name != 'stlawrence' and not zoomed:
            continue
        p = ring_path(view, pts, 0.8, close=False)
        if p:
            w = rw * (1.6 if name == 'chelan' and view.ppd > 200 else 1) * (0.6 if name in ('lakewa', 'hoodcanal') else 1)
            out.append(f'<path d="{p}" fill="none" stroke="{c["water"]}" stroke-width="{w}" stroke-linejoin="round" stroke-linecap="round"/>')
    if zoomed:
        roads = [ring_path(view, pts, 0.8, close=False) for pts in ROADS.values()]
        roads = ' '.join(r for r in roads if r)
        big = view.ppd > 200
        out.append(f'<path d="{roads}" fill="none" stroke="{c["casing"]}" stroke-width="{4.4 if big else 3.2}" stroke-linejoin="round" stroke-linecap="round"/>')
        out.append(f'<path d="{roads}" fill="none" stroke="{c["road"]}" stroke-width="{2.6 if big else 1.8}" stroke-linejoin="round" stroke-linecap="round"/>')
    font = 'font-family="Arial, Helvetica, sans-serif"'
    if labels and zoomed:
        for name, lon, lat in PEAKS:
            x, y = view.xy(lon, lat)
            if view.inside(x, y, -10):
                out.append(f'<path d="M{x - 5:.1f} {y + 4:.1f} L{x:.1f} {y - 5:.1f} L{x + 5:.1f} {y + 4:.1f}Z" fill="{c["peak"]}"/>')
                if view.ppd > 120:
                    out.append(f'<text x="{x + 8:.1f}" y="{y + 4:.1f}" {font} font-size="10.5" font-style="italic" fill="{c["peak"]}">{name}</text>')
        maxrank = 1 if view.ppd < 90 else (2 if view.ppd < 200 else 4)
        for name, lon, lat, rank in CITIES:
            if rank > maxrank:
                continue
            x, y = view.xy(lon, lat)
            if view.inside(x, y, -20):
                out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.6" fill="{c["city"]}"/>')
                fs = 12.5 if rank == 1 else 11.5
                fw = '700' if rank == 1 else '400'
                out.append(f'<text x="{x + 6:.1f}" y="{y - 5:.1f}" {font} font-size="{fs}" font-weight="{fw}" fill="{c["label"]}" stroke="{c["land"]}" stroke-width="3" paint-order="stroke">{name}</text>')
        for name, lon, lat, rot in [('CASCADE RANGE', -121.35, 47.25, -72), ('OLYMPIC MOUNTAINS', -123.65, 47.62, 0),
                                    ('WASHINGTON', -119.1, 47.45, 0), ('OREGON', -120.4, 45.25, 0),
                                    ('IDAHO', -116.3, 47.2, -90), ('BRITISH COLUMBIA', -120.7, 49.55, 0)]:
            x, y = view.xy(lon, lat)
            if view.inside(x, y, -30):
                out.append(f'<text x="{x:.1f}" y="{y:.1f}" {font} font-size="11" letter-spacing="3" fill="{c["state"]}" text-anchor="middle" transform="rotate({rot} {x:.1f} {y:.1f})">{name}</text>')
        for name, lon, lat in [('Pacific Ocean', -125.2, 47.0), ('Puget Sound', -122.55, 47.45)]:
            x, y = view.xy(lon, lat)
            if view.inside(x, y, -30):
                out.append(f'<text x="{x:.1f}" y="{y:.1f}" {font} font-size="12" font-style="italic" fill="{c["waterlabel"]}" text-anchor="middle">{name}</text>')
    elif labels:
        for code in STATES:
            rings = state_rings(code)
            ring = max(rings, key=len)
            pts = [view.xy(lo, la) for lo, la in ring]
            a = cx = cy = 0
            for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
                f = x1 * y2 - x2 * y1
                a += f; cx += (x1 + x2) * f; cy += (y1 + y2) * f
            if abs(a) < 1:
                continue
            cx /= 3 * a; cy /= 3 * a
            area = abs(a) / 2
            if area < 1800 or not view.inside(cx, cy, -10):
                continue
            nudge = {'FL': (18, 10), 'MI': (14, 26), 'LA': (-10, -6), 'CA': (-8, 0), 'ID': (2, 16), 'KY': (8, 2)}.get(code, (0, 0))
            out.append(f'<text x="{cx + nudge[0]:.1f}" y="{cy + nudge[1] + 4:.1f}" {font} font-size="10" letter-spacing="1.5" fill="{c["state"]}" text-anchor="middle">{code}</text>')
        for name, lon, lat in [('CANADA', -100, 52.5), ('MEXICO', -104, 26.5)]:
            x, y = view.xy(lon, lat)
            if view.inside(x, y, -20):
                out.append(f'<text x="{x:.1f}" y="{y:.1f}" {font} font-size="12" letter-spacing="5" fill="{c["state"]}" text-anchor="middle">{name}</text>')
        for name, lon, lat in [('Pacific Ocean', -128, 36), ('Atlantic Ocean', -69, 34.5), ('Gulf of Mexico', -90, 26.0)]:
            x, y = view.xy(lon, lat)
            if view.inside(x, y, -20):
                out.append(f'<text x="{x:.1f}" y="{y:.1f}" {font} font-size="12" font-style="italic" fill="{c["waterlabel"]}" text-anchor="middle">{name}</text>')
    out.append('</svg>')
    return '\n'.join(out)


# ---------------------------------------------------------------- clustering
def cluster(view, reports, radius, margin=40, exclude=()):
    pts = []
    for r in reports:
        if not r['position'] or r['id'] in exclude:
            continue
        x, y = view.xy(r['position']['lng'], r['position']['lat'])
        if view.inside(x, y, margin):
            pts.append((x, y, r))
    pts.sort(key=lambda p: (p[1], p[0]))
    used = [False] * len(pts)
    groups = []
    for i, (x, y, r) in enumerate(pts):
        if used[i]:
            continue
        g = []
        for j in range(i, len(pts)):
            if not used[j] and abs(pts[j][0] - x) <= radius and abs(pts[j][1] - y) <= radius and \
                    math.hypot(pts[j][0] - x, pts[j][1] - y) <= radius:
                used[j] = True
                g.append(pts[j])
        groups.append(g)
    # merge visually overlapping clusters

    def size(n):
        return 1 if n == 1 else (32 if n < 10 else 40 if n < 100 else 50 if n < 1000 else 60)

    changed = True
    while changed:
        changed = False
        cents = [(sum(p[0] for p in g) / len(g), sum(p[1] for p in g) / len(g), len(g)) for g in groups]
        for a in range(len(groups)):
            for b in range(a + 1, len(groups)):
                ax, ay, an = cents[a]; bx, by, bn = cents[b]
                need = (size(an) + size(bn)) / 2 + 6 if an > 1 and bn > 1 else (size(max(an, bn)) / 2 + 16)
                if math.hypot(ax - bx, ay - by) < need:
                    groups[a] += groups[b]
                    groups.pop(b)
                    changed = True
                    break
            if changed:
                break
    out = []
    for g in groups:
        x = sum(p[0] for p in g) / len(g); y = sum(p[1] for p in g) / len(g)
        reps = [p[2] for p in g]
        if len(g) == 1:
            x, y = g[0][0], g[0][1]
        a = sum(1 for r in reps if cls(r) == 'A')
        out.append(dict(x=x, y=y, n=len(g), a=a, reports=reps, size=size(len(g))))
    return out


def in_view(view, reports, x0=0, y0=0, x1=None, y1=None):
    x1 = view.W if x1 is None else x1
    y1 = view.H if y1 is None else y1
    res = []
    for r in reports:
        if not r['position']:
            continue
        x, y = view.xy(r['position']['lng'], r['position']['lat'])
        if x0 <= x <= x1 and y0 <= y <= y1:
            res.append(r)
    return res


def miles(a, b):
    la1, lo1 = math.radians(a['lat']), math.radians(a['lng'])
    la2, lo2 = math.radians(b['lat']), math.radians(b['lng'])
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 3958.8 * 2 * math.asin(math.sqrt(h))


def year_hist(reports, y0=1950, y1=2026):
    c = collections.Counter()
    for r in reports:
        v = r['reported_date'].get('value')
        if v:
            y = int(v[:4])
            if y0 <= y <= y1:
                c[y] += 1
    return [(y, c[y]) for y in range(y0, y1 + 1)]
