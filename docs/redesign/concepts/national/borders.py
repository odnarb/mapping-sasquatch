"""Build a small North American outline for the concept's offline mode.

Reads the project's state coverage and the public-domain Natural Earth
1:50m GeoJSON release. All boundary lines use a consistent shoreline, since
the local political polygons include offshore territorial boundaries.
Usage: python borders.py  (Python 3.10+, no packages needed.)
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen
import json

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
SOURCE = 'https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_50m_'


def fetch(name):
    with urlopen(SOURCE + name + '.geojson', timeout=35) as response:
        return json.load(response)['features']


def simplify(line, eps):
    """Douglas-Peucker pass, preserving closed rings."""
    x, y = line[0]
    dx, dy = line[-1][0] - x, line[-1][1] - y
    length = dx*dx + dy*dy or 1
    max_dist = eps**2
    split = None
    for i, (px, py) in enumerate(line[1:-1], 1):
        t = max(0., min(1., ((px-x)*dx+(py-y)*dy) / length))
        dist = (px-x-t*dx)**2 + (py-y-t*dy)**2
        if dist > max_dist:
            max_dist, split = dist, i
    if split is None:
        return [line[0], line[-1]]
    return simplify(line[:split+1], eps)[:-1] + simplify(line[split:], eps)


def polygons(feature):
    geometry = feature['geometry']
    paths = geometry['coordinates']
    return paths if geometry['type'] == 'MultiPolygon' else [paths]


def rings(feature, eps):
    for polygon in polygons(feature):
        for n, line in enumerate(polygon):
            if len(line) < 4:
                continue
            # Join Aleutian islands from the two sides of the 180° meridian.
            if line[0][0] > 150:
                line = [[lng-360, lat] for lng, lat in line]
            lng, lat = line[0]
            if not (-195 <= lng <= -10 and -57 < lat <= 85):
                continue
            # Keep little islands close to the mainland, simplify arctic shores.
            tol = eps * (2.0 if lat > 60 or lat < 13 else 1.0)
            pts = simplify(line, tol)
            if len(pts) < 4:
                if n == 0:
                    break
                continue
            yield [[round(x, 3), round(y, 3)] for x, y in pts]


def label(name, x, y, kind, zoom):
    return dict(name=name, lng=round(x, 3), lat=round(y, 3), kind=kind, minZoom=zoom)


def build(states, countries, lakes, cities, eps):
    wanted = set(json.loads((ROOT/'data/US-States-Polygons-Map.json').read_text()))
    regions, water, labels = [], [], []
    for f in states:
        p = f['properties']
        country = p['iso_a2']
        if country not in {'CA', 'US'}:
            continue
        if country == 'US':
            wanted.discard(p['postal'])
        name = p['name']
        regions.append(dict(name=name, country=country, rings=list(rings(f, eps))))
        z = 5 if p['postal'] not in {'CT','DE','MD','RI','NJ','VT','NH','DC','MA','PE'} else 7
        labels.append(label(name,p['longitude'],p['latitude'],'state',z))
    assert not wanted, wanted
    for f in countries:
        p = f['properties']
        if p['CONTINENT'] not in {'North America','South America'}:
            continue
        country = p['ISO_A2']
        if country in {'CA','US'}:
            continue
        country_rings = list(rings(f, eps * (1.15 if country=='MX' else 2.2)))
        if country_rings:
            regions.append(dict(name=p['NAME'],country=country,rings=country_rings))
    for f in lakes:
        p = f['properties']
        lng, lat = polygons(f)[0][0][0]
        if -169 <= lng <= -52 and 12 <= lat < 75:
            paths = list(rings(f,eps * 1.2))
            if paths:
                water.append(dict(name=p['name'] or '',rings=paths))
    for name, x, y in [('United States', -101.4, 39.5),('Canada', -104.1, 55.3),
                       ('Mexico', -102.3, 24.1),('Greenland', -42.0, 73.3),
                       ('Cuba', -78.4, 21.7)]:
        labels.append(label(name,x,y,'country',2 if name != 'Cuba' else 5))
    for f in sorted(cities,key=lambda c: -c['properties']['pop_max']):
        p = f['properties']
        if p['iso_a2'] not in {'US','CA','MX','PR','CU','GT','JM'}:
            continue
        z = max(3, min(9, int(p['min_zoom']) + 1))
        labels.append(label(' '.join(p['name'].split()),p['longitude'],p['latitude'],'city',z))
    labels.sort(key=lambda l: l['minZoom'])
    return {'regions':regions, 'lakes':water, 'labels':labels,
            'source':'Natural Earth, public domain · naturalearthdata.com'}


if __name__ == '__main__':
    with ThreadPoolExecutor(4) as pool:
        raw = list(pool.map(fetch,['admin_1_states_provinces','admin_0_countries',
                                   'lakes','populated_places_simple']))
    for tolerance in [.014, .018, .021, .025, .031, .041, .051, .06, .071, .083, .095, .11, .14]:
        obj = build(*raw,tolerance)
        blob = json.dumps(obj,ensure_ascii=False,separators=(',',':')).encode()
        if len(blob) < 395000:
            break
    assert len(blob) < 400000
    (HERE/'borders.json').write_bytes(blob)
    print('bytes',len(blob),'simplification',tolerance,
          'features',{k:len(v) for k,v in obj.items() if k!='source'})
