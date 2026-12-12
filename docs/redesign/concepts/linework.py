"""Render aligned Olympic Peninsula water/road masks from OpenFreeMap MVT.

Frame: Web Mercator z9, tile x [77,84), y [176,182), 1792 x 1536px.
Source: OpenFreeMap / OpenMapTiles, OpenStreetMap contributors (ODbL).
Credit when publishing: https://openfreemap.org/ and
https://www.openstreetmap.org/copyright . No labels or inferred geometry.

Python standard library and Pillow only. Run with --fetch to retrieve the
12 fixed z8 tiles, then render. Existing tile files are reused.
"""
from __future__ import annotations
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from pathlib import Path
import struct
import urllib.request
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[3]
CACHE = ROOT / 'tmp/olympic-base'
OUT = ROOT / 'docs/redesign/concepts/art'
BASE = 'https://tiles.openfreemap.org/planet/20261122_124456_pt'
TILES = [(x,y) for y in range(88,91) for x in range(38,42)]
SIZE = (1792,1536)
AA = 3

def varint(buf, pos):
    value = shift = 0
    while True:
        byte = buf[pos]; pos += 1
        value |= (byte & 127) << shift
        if byte < 128: return value, pos
        shift += 7
        if shift > 70: raise ValueError('Invalid protobuf integer')

def fields(buf):
    pos = 0
    while pos < len(buf):
        tag,pos = varint(buf,pos); wire = tag & 7
        if wire == 0: value,pos = varint(buf,pos)
        elif wire == 2:
            n,pos = varint(buf,pos); value = buf[pos:pos+n]; pos += n
        elif wire in (1,5):
            n = 8 if wire == 1 else 4; value = buf[pos:pos+n]; pos += n
        else: raise ValueError(f'Unsupported protobuf wire {wire}')
        yield tag >> 3,wire,value

def packed(buf):
    pos = 0; values = []
    while pos < len(buf):
        value,pos = varint(buf,pos); values.append(value)
    return values

def value(buf):
    for tag,wire,v in fields(buf):
        if tag == 1:return v.decode('utf-8')
        if tag == 2:return struct.unpack('<f',v)[0]
        if tag == 3:return struct.unpack('<d',v)[0]
        if tag == 6:return (v >> 1) ^ -(v & 1)
        if tag == 7:return bool(v)
        return v

def decode(buf):
    if buf[:2] == b'\x1f\x8b':buf=gzip.decompress(buf)
    layers = {}
    for tag,_,raw in fields(buf):
        if tag != 3:continue
        keys=[]; vals=[]; features=[]; name=''; extent=4096
        for tag,_,v in fields(raw):
            if tag == 1:name=v.decode('utf-8')
            elif tag == 2:features.append(v)
            elif tag == 3:keys.append(v.decode('utf-8'))
            elif tag == 4:vals.append(value(v))
            elif tag == 5:extent=v
        decoded=[]
        for feature in features:
            tags=[]; geometry=[]; typ=0
            for tag,_,v in fields(feature):
                if tag == 2:tags=packed(v)
                elif tag == 3:typ=v
                elif tag == 4:geometry=packed(v)
            props={keys[tags[i]]:vals[tags[i+1]] for i in range(0,len(tags),2)}
            decoded.append((typ,props,geometry))
        layers[name]=(extent,decoded)
    return layers

def paths(commands):
    x=y=i=0; result=[]; ring=[]
    while i < len(commands):
        cmd=commands[i]&7; count=commands[i]>>3; i+=1
        if cmd in (1,2):
            for _ in range(count):
                dx,dy=commands[i:i+2]; i+=2
                x+=(dx>>1)^-(dx&1); y+=(dy>>1)^-(dy&1)
                if cmd==1:
                    if ring:result.append(ring)
                    ring=[]
                ring.append((x,y))
        elif cmd==7:
            if ring:
                ring.append(ring[0]); result.append(ring); ring=[]
        else:raise ValueError(f'Invalid MVT geometry command {cmd}')
    if ring:result.append(ring)
    return result

def fetch(tile):
    x,y=tile; path=CACHE/f'8-{x}-{y}.pbf'
    if not path.exists():
        request=urllib.request.Request(f'{BASE}/8/{x}/{y}.pbf',headers={'User-Agent':'MappingSasquatch-design-preview/1.0'})
        with urllib.request.urlopen(request,timeout=30) as response:payload=response.read()
        decode(payload)  # Fail before caching invalid responses.
        path.write_bytes(payload)
    return path

def render():
    water=Image.new('L',(SIZE[0]*AA,SIZE[1]*AA),0)
    roads=Image.new('L',water.size,0)
    wd=ImageDraw.Draw(water); rd=ImageDraw.Draw(roads)
    counts=Counter(); layer_counts=Counter(); road_features=[]; river_features=[]
    for tx,ty in TILES:
        tile=decode((CACHE/f'8-{tx}-{ty}.pbf').read_bytes())
        for name,(extent,features) in tile.items():
            layer_counts[name]+=len(features)
            if name not in ('water','waterway','transportation'):continue
            for typ,props,geom in features:
                kind=props.get('class','unknown')
                rings=paths(geom)
                def project(p):return ((tx*512-77*256+p[0]*512/extent)*AA,(ty*512-176*256+p[1]*512/extent)*AA)
                if name=='water' and typ==3:
                    for ring in rings:
                        area=sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(ring,ring[1:]))
                        wd.polygon([project(p) for p in ring],fill=255 if area>0 else 0)
                    counts['water_polygons']+=1
                elif name=='waterway' and typ==2 and kind in ('river','canal'):
                    river_features.extend([project(p) for p in ring] for ring in rings)
                    counts[f'waterway_{kind}']+=1
                elif name=='transportation' and typ==2 and kind in ('motorway','trunk','primary','secondary'):
                    # Minor/access tracks, railways and tertiary roads are omitted.
                    main=kind in ('motorway','trunk','primary')
                    road_features.append((main,[[project(p) for p in ring] for ring in rings]))
                    counts[f'road_{kind}']+=1
    # Draw rivers under bright open water by taking a pixelwise maximum.
    river=Image.new('L',water.size,0); rivdraw=ImageDraw.Draw(river)
    for ring in river_features:
        if len(ring)>1:rivdraw.line(ring,fill=135,width=AA,joint='curve')
    from PIL import ImageChops
    water=ImageChops.lighter(water,river)
    # Draw secondary first so main corridors remain white at intersections.
    for main,rings in sorted(road_features,key=lambda f:f[0]):
        for ring in rings:
            if len(ring)>1:rd.line(ring,fill=255 if main else 150,width=9 if main else 5,joint='curve')
    water.resize(SIZE,Image.Resampling.LANCZOS).save(OUT/'hydro.png')
    roads.resize(SIZE,Image.Resampling.LANCZOS).save(OUT/'roads.png')
    manifest={'source':BASE,'attribution':'OpenFreeMap / OpenMapTiles / OpenStreetMap contributors, ODbL','tile_zoom':8,'tiles':TILES,'frame':{'zoom':9,'x':[77,84],'y':[176,182],'tile_size':256,'size':SIZE},'mask_mode':'8-bit L; black background, water255, river135, mainroads255, secondary150','main_road_width_px':3,'secondary_road_width_px':5/3,'antialias_supersampling':AA,'features':dict(counts),'all_layer_counts':dict(layer_counts),'limitations':['Source geometry is generalized at vector tile zoom8.','Masks include no labels, administrative borders, railways or minor roads.','Water/roads do not indicate report locations or encounter accuracy.']}
    (CACHE/'linework-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(manifest,indent=2))

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--fetch',action='store_true'); args=parser.parse_args()
    CACHE.mkdir(parents=True,exist_ok=True); OUT.mkdir(parents=True,exist_ok=True)
    if args.fetch:
        with ThreadPoolExecutor(max_workers=3) as pool:list(pool.map(fetch,TILES))
    render()

if __name__=='__main__':main()
