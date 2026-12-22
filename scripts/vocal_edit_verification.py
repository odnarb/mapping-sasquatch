"""Alternate channel test of the edit graph using native sample clocks.

For every supported candidate, use the unselected channel where present.
On each 100 ms span, fit a lag in 30 ms either side using the first 35 ms,
then test the last 55 ms at that lag and the already estimated clock rate.
Repeat the entire local lag fit at displaced locations. The original path
search saw the same times on correlated channels: this is a robustness
check only. First-difference and raw waveform signs must agree.
"""
from collections import Counter
import csv
from functools import lru_cache
import hashlib
import json
import subprocess
import numpy as np

from vocal_scan import ROOT, OUT
from vocal_native_check import peak, SR
from vocal_reuse_index import union

STEP = SR//10
FIT = round(.035*SR)
TEST = round(.045*SR)
PAD = round(.030*SR)
SHIFTS = (0, -.8,.8,-1.4,1.4,-2.3,2.3,-3.8,3.8)


def decode(row):
    path = (ROOT/row["path"]).resolve()
    path.relative_to(ROOT.resolve())
    if int(row["rate"]) != SR or hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
        raise ValueError("Unexpected rate or changed source")
    ch = int(row["channels"])-1-int(row["selected_channel"])
    if ch not in (0,1):
        raise ValueError("Expected mono or stereo")
    data = subprocess.check_output(["ffmpeg","-v","error","-nostdin","-xerror","-i",str(path),
                                    "-map","0:a:0","-af",f"pan=mono|c0=c{ch}","-f","f32le","pipe:1"])
    x = np.frombuffer(data,dtype="<f4")
    if not np.isfinite(x).all():
        raise ValueError("Non-finite signal")
    return x


def similarity(a,b):
    a = a-a.mean()
    b = b-b.mean()
    xx, yy = a@a, b@b
    if min(xx,yy) < len(a)*1.e-10:
        return 0.
    return float((a@b)/np.sqrt(xx*yy))


def verify(probe,y,q):
    if q < PAD or q+STEP+PAD > len(y):
        return None
    lag = peak(probe[:FIT],y[q-PAD:q+FIT+PAD])
    if lag is None:
        return (0,0,0,False)
    at = q-PAD+lag
    a, b = probe[TEST:], y[at+TEST:at+STEP].astype(float)
    r = similarity(a,b)
    d = similarity(np.diff(a),np.diff(b))
    return r,d,lag-PAD,abs(r)>=.70 and abs(d)>=.50 and r*d>0


def verify_path(x,y,path,shifts=SHIFTS):
    rate, offset = path["rate"],path["offset"]
    if not .975 <= rate <= 1.025:
        raise ValueError("Unsupported clock rate")
    dst = np.arange(STEP)/rate
    src = np.arange(int(np.ceil(dst[-1]))+1)
    hit = {t:[] for t in shifts}
    n = Counter()
    lag = []
    for k in range(round(10*path["begin"]), round(10*path["end"])):
        start = k*STEP
        if start < 0 or start+len(src) > len(x):
            continue
        probe = np.interp(dst,src,x[start:start+len(src)])
        q = round((k*.1*rate + offset)*SR)
        for t in shifts:
            v = verify(probe,y,q+round(t*SR))
            if v is None:
                continue
            n[t] += 1
            if v[-1]:
                hit[t].append((k/10,(k+1)/10))
                if t == 0:
                    lag.append(v[2])
    stats = {}
    for t in shifts:
        spans = union(hit[t])
        stats[str(t)] = dict(n=n[t],hits=len(hit[t]),longest=round(max((b-a for a,b in spans),default=0),3),
                             runs=[[a,b] for a,b in spans if b-a>=.5-1e-8])
    return dict(a=path["a"], b=path["b"], begin=path["begin"], end=path["end"],
                rate=rate, offset=offset, samples=stats,
                median_lag_ms=float(np.median(lag)*1000/SR) if lag else None)


def run():
    with (OUT/"inventory.csv").open(encoding="utf-8-sig") as f:
        inv = {r["id"]:r for r in csv.DictReader(f)}
    graph = OUT/"edit_graph.json"
    obj = json.loads(graph.read_text())
    history = {(r["a"],r["b"]) for r in obj["edges"] if r["prior_rows"]}
    @lru_cache(maxsize=3)
    def audio(k):
        return decode(inv[k])
    data = []
    for i,path in enumerate(obj["routes"]):
        a,b = path["a"],path["b"]
        result = verify_path(audio(a),audio(b),path)
        result["prior"] = tuple(sorted((a,b))) in history
        data.append(result)
        if (i+1)%20 == 0:
            print(i+1,"paths checked", flush=True)
    out = dict(graph_sha256=hashlib.sha256(graph.read_bytes()).hexdigest(),
               sample_rate=SR, results=data)
    (OUT/"edit_verification.json").write_text(json.dumps(out,indent=2,allow_nan=False)+"\n")
    for t in SHIFTS:
        selected = [(v["a"],v["b"]) for v in data if v["samples"][str(t)]["runs"]]
        print(t, len(selected), len(set(tuple(sorted(x)) for x in selected)))


if __name__ == "__main__":
    run()
