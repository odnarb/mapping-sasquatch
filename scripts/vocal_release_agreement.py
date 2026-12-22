"""Measure event repeatability on shared waveform passages across releases.

Requires native dense and spectral path reports, plus the matching inventory.
No listener annotations. A robust feature must survive the available transfers.
Matching a copy does not imply a meaningful unit. A passage is used only once
per source clock. Nuisance shifts are descriptive, not independent controls.
"""
from collections import defaultdict
import json

import numpy as np

from vocal_scan import OUT, SR
from vocal_segments import envelopes, cores, candidates, describe, spectral_centers, time_s
from vocal_short_replays import read_csv, load_audio

DEST = OUT/"release_agreement.json"
FIXED, WARP = "v2_09_mp3", "v2_05_mp3"
METHODS = ("env2","env4","env6","spec40","spec60")
PAD = .20


def blocks(inv):
    """Use native fixed shifts if independently corroborated, fitted slopes in the other set."""
    for p in sorted((OUT/"native_check/dense").glob(FIXED+"__*.json")):
        r = json.loads(p.read_text())
        a,b = r["query"],r["reference"]
        if any(r["source_hashes"][k]!=inv[k]["sha256"] for k in (a,b)):
            raise ValueError("Mismatched native inputs")
        for line in r["offsets"]:
            for w in line["intervals"]:
                start,end = w["query_start_s"],w["query_end_s"]
                yield dict(a=a,b=b,lo=start,hi=end,s=1.,t=line["lag_samples"]/r["sr"])
    for p in sorted((OUT/"reuse_tracks").glob(WARP+"_0__*_primary.json")):
        r = json.loads(p.read_text())
        a,b = r["query"],r["reference"]
        if r["sha256"]!=inv[b]["sha256"] or r["source_sha256"]!=inv[a]["sha256"]:
            raise ValueError("Mismatched variable-speed inputs")
        for line in r["paths"]:
            if line["summary"]["supported"] and a!=b:
                yield dict(a=a,b=b,lo=line["first"]-.4,hi=line["last"]+.4,
                           s=line["rate"],t=line["offset_s"])


def distinct(rows):
    """Longest support first. Subtract allocated portions and retain >=1.2 s chunks."""
    used = defaultdict(list)
    chosen = []
    for row in sorted(rows,key=lambda v:(v["lo"]-v["hi"],v["b"],v["lo"])):
        todo = [(row["lo"],row["hi"])]
        for x,y in used[row["a"]]:
            todo = [(lo,hi) for a,b in todo for lo,hi in ((a,min(x,b)),(max(y,a),b)) if hi>lo]
        for lo,hi in todo:
            if hi-lo >= 1.2-1e-8:
                used[row["a"]].append((lo,hi))
                chosen.append(dict(row,lo=lo+PAD,hi=hi-PAD))
    return chosen


def detect(y):
    env, power = envelopes(y)
    methods = {"spec40":spectral_centers(power,.4),"spec60":spectral_centers(power,.6)}
    for dip in (2,4,6):
        peaks = candidates(env["mid"],dip)
        methods["env"+str(dip)] = [time_s(i) for i,d in peaks]
        if dip==4:
            events = list(cores(env["mid"],peaks))
            describe(y,events)
    return {k:np.array(t) for k,t in methods.items()}, {e["center_s"]:e for e in events}


def pair(a,b,tol=.03):
    """Neighbor spacing is at least 80 ms. Distance tolerance stays below half."""
    if not len(a) or not len(b):
        return np.array([],int),np.array([],int)
    ai,bi = np.where(np.abs(a[:,None]-b[None,:]) <= tol+1e-7)
    if len(set(ai))!=len(ai) or len(set(bi))!=len(bi):
        raise ValueError("Ambiguous event assignment")
    return ai,bi


def shifted(a,b,length):
    """Rotate the reference set by the same fractions in every passage.
    Near the wrap a single pair may have two alignments. Count at most one.
    """
    if not len(a) or not len(b):
        return np.zeros(99,int)
    shifts = length*np.arange(1,100)/100
    delta = a[None,:,None]-((b[None,None,:]+shifts[:,None,None]) % length)
    hits = np.abs(delta)<=.0300001
    return np.minimum(hits.any(1).sum(1),hits.any(2).sum(1))


def compare(rows, events, mode):
    totals = {}
    for key in METHODS:
        counts = np.zeros(99,int)
        nsource = nref = paired = close = 0
        cents, errors, pitch_status, jumps = [],[],[],[]
        for r in rows:
            a,b,s,t,lo,hi = (r[k] for k in ("a","b","s","t","lo","hi"))
            source,sa = events[(a,0)]
            ref,rb = events[(b,mode)]
            x = source[key]
            x = x[(x>=lo)&(x<hi)]
            y = ref[key]
            z = (y-t)/s
            keep = (z>=lo)&(z<hi)
            y,z = y[keep],z[keep]
            ai,bi = pair(x,z)
            nsource += len(x)
            nref += len(y)
            paired += len(ai)
            dist = abs(x[ai]-z[bi])
            close += int((dist<=.0100001).sum())
            errors.extend(dist.tolist())
            counts += shifted(x-lo,z-lo,hi-lo)
            if key!="env4":
                continue
            for i,j in zip(ai,bi):
                e,f = sa[x[i]],rb[y[j]]
                v,w = e["center_hz"],f["center_hz"]
                pitch_status.append(int(bool(v))+2*int(bool(w)))
                jumps.append(int(e["octave_flag"])+2*int(f["octave_flag"]))
                if v and w:
                    cents.append(float(abs(1200*np.log2(s*w/v))))
        denom = nsource+nref
        if denom == 0:
            raise ValueError("No events")
        line = dict(source=nsource,ref=nref,pairs=paired,f1=2*paired/denom,
                    close=close,f1_10ms=2*close/denom,
                    median_ms=1000*float(np.median(errors)) if errors else None,
                    shift_median_f1=2*float(np.median(counts))/denom,
                    shift_max_f1=2*int(counts.max())/denom)
        if key=="env4":
            line.update(pitch=np.bincount(pitch_status,minlength=4).tolist(),
                        octave_jump=np.bincount(jumps,minlength=4).tolist(),
                        median_cents=float(np.median(cents)) if cents else None,
                        agreement50=sum(v<=50 for v in cents),
                        octave_flips=sum(abs(v-1200)<=50 for v in cents))
        totals[key] = line
    return totals


def run():
    inv = {r["id"]:r for r in read_csv(OUT/"inventory.csv")}
    chosen = distinct(list(blocks(inv)))
    events = {}
    for key in sorted({w[z] for w in chosen for z in ("a","b")}):
        r = inv[key]
        for mode in (0,1):
            if mode and key in (FIXED,WARP):
                continue
            events[key,mode] = detect(load_audio(r,int(r["selected_channel"])^mode))
    report = dict(blocks=chosen, counts={}, convention="pitch and octave flags: neither, source only, reference only, both")
    for key in (FIXED,WARP):
        subset = [w for w in chosen if w["a"]==key]
        for mode in (0,1):
            stats = compare(subset,events,mode)
            label = key+("_alt" if mode else "_primary")
            report["counts"][label] = stats
            print(label,len(subset),round(sum(x["hi"]-x["lo"] for x in subset),1),
                  [round(stats[k]["f1"],3) for k in METHODS],stats["env4"],flush=True)
    DEST.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")


if __name__=="__main__":
    run()
