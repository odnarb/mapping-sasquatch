"""Investigate octave disagreements on fixed-delay, cross-release matches.

Requires vocal_release_agreement.py. Native stereo lags fix the mapping.
Use 16 kHz windows as in the original pitch picker. Distinguish the
bias from centering the same analysis on different local energy maxima.
These tests cannot identify which extremum is the physical glottal period.
"""
import json

import numpy as np

from vocal_release_agreement import DEST as AGREEMENT, FIXED, pair
from vocal_scan import OUT, SR, N, LAGS, metrics
from vocal_short_replays import read_csv, load_audio, corr

DEST = OUT/"octave_audit.json"


def ac_candidates(y):
    """Positive local peaks of the taper-corrected normalized autocorrelation."""
    y = np.asarray(y,dtype=float)
    w = np.hanning(len(y))
    power = abs(np.fft.rfft(w*(y-y.mean()),len(y)*2))**2
    ac = np.fft.irfft(power)[:LAGS[-1]+2]
    tw = np.fft.irfft(abs(np.fft.rfft(w,len(y)*2))**2)[:LAGS[-1]+2]
    if ac[0] <= 1e-20:
        return {}
    ac *= tw[0]/(ac[0]*tw)
    lags = LAGS[(ac[LAGS]>=ac[LAGS-1])&(ac[LAGS]>ac[LAGS+1])&(ac[LAGS]>0)]
    return {int(k):float(ac[k]) for k in lags}


def choose(candidates, ratio=.90):
    if not candidates:
        return None
    best = max(candidates.values())
    first = min(k for k,v in candidates.items() if v>=best*ratio)
    return SR/first if candidates[first]>=.6 else None


def clip(y,t,n=N):
    i = round(t*SR)
    if i-n//2<0 or i+n//2>len(y):
        raise ValueError("Incomplete clip")
    return y[i-n//2:i+n//2]


def gap(x,y):
    return abs(float(1200*np.log2(x/y))) if x and y else None


def octave(x,y):
    delta = gap(x,y)
    return delta is not None and abs(delta-1200)<=50


def event_list(rows, block, name):
    return np.array([float(r["center_s"]) for r in rows if r["id"]==block[name] and r["band"]=="mid"
                     and block["lo"]<=(float(r["center_s"])-(block["t"] if name=="b" else 0))<block["hi"]])


def detail(x,y,tx,ty):
    out = {}
    for n in (768,N,1280,1536):
        a,b = [ac_candidates(clip(z,t,n)) for z,t in ((x,tx),(y,ty))]
        out[n] = dict(choices=[[v,choose(a,v),choose(b,v)] for v in (.8,.85,.9,.95,1.)],
                      source_peaks=sorted(a.items(),key=lambda p:-p[1])[:5],
                      reference_peaks=sorted(b.items(),key=lambda p:-p[1])[:5])
    return out


def run():
    rows = read_csv(OUT/"segments/events.csv")
    inv = {r["id"]:r for r in read_csv(OUT/"inventory.csv")}
    blocks = [r for r in json.loads(AGREEMENT.read_text())["blocks"] if r["a"]==FIXED]
    audio = {k:load_audio(inv[k],int(inv[k]["selected_channel"]))
             for k in {FIXED}|{r["b"] for r in blocks}}
    report = []
    for r in blocks:
        a,b = [event_list(rows,r,k) for k in ("a","b")]
        ai,bi = pair(a,b-r["t"])
        x,y = audio[FIXED],audio[r["b"]]
        for ta,tb in zip(a[ai],b[bi]):
            ta,tb = float(ta),float(tb)
            exact = ta+r["t"]
            frames = np.stack([clip(x,ta),clip(y,tb),clip(y,exact),clip(x,tb-r["t"])])
            f,g,h,k = [float(v) or None for v in metrics(frames)[:,2]]
            entry = dict(source=ta,ref=r["b"],reference=tb,shift_ms=1000*(exact-tb),
                         aligned_corr=float(corr(frames[0],frames[2])),
                         pitches=[f,g,h,k], original=octave(f,g), same_a=octave(f,h), same_b=octave(k,g))
            if any(entry[w] for w in ("original","same_a","same_b")):
                entry["local"] = detail(x,y,ta,tb)
                entry["aligned"] = detail(x,y,ta,exact)
                print(ta,r["b"],tb,round(entry["aligned_corr"],4),entry["pitches"])
            report.append(entry)
    summary = {}
    for name,i,j in (("original",0,1),("same_a",0,2),("same_b",3,1)):
        gaps = [gap(e["pitches"][i],e["pitches"][j]) for e in report]
        summary[name] = dict(available=sum(g is not None for g in gaps),
                             close=sum(g is not None and g<=50 for g in gaps),
                             octaves=sum(e[name] for e in report))
    print(len(report),summary)
    DEST.write_text(json.dumps(dict(summary=summary,events=report),indent=2,allow_nan=False)+"\n")


if __name__=="__main__":
    run()
