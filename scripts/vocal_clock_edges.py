"""Second clock diagnostic with a narrow, bounded rise response.

The initial broad onset saturates near large steps. Here each rise can
support at most one of the given schedule markers, even at half rate.
This change followed inspection of the first screen. The second screen
remains exploratory. Use --power first with fresh human digit takes.
"""
import argparse
import hashlib
import json
from pathlib import Path
import time

import numpy as np

from vocal_clock_search import (DEST, SOURCE, SCALES, TRAIN, read_times, assess)
from vocal_clock_power import carrier, stimulus, scan, localize
from vocal_short_replays import read_csv, load_audio
from vocal_scan import OUT
from vocal_digits import BASE
from vocal_open_set import data
from vocal_segments import envelopes

SEED = 8132255


def edge_curve(db):
    """40 ms log-energy difference with 70 ms suppression and ±40 ms support."""
    if not np.isfinite(db).all():
        raise ValueError("Non-finite envelope")
    output = np.zeros(len(db),dtype=np.float32)
    if len(db)<12:
        return output
    valid = np.maximum(db,-80.)
    diff = np.zeros(len(db))
    diff[2:-2] = np.where(valid[4:]>-70,valid[4:]-valid[:-4],0.)
    idx = np.flatnonzero((diff[1:-1]>diff[:-2])&(diff[1:-1]>=diff[2:])&(diff[1:-1]>=3))+1
    busy = np.zeros(len(db),bool)
    for i in idx[np.argsort(-diff[idx],kind="stable")]:
        if busy[i]:
            continue
        busy[max(0,i-6):i+7] = True
        a,b = max(0,i-4),min(len(db),i+5)
        u = np.arange(a,b)-i
        peak = diff[i]/(diff[i]+6)
        output[a:b] = np.maximum(output[a:b],peak*np.exp(-.5*(u/2.5)**2))
    return output


def spacing(stamps):
    t = np.concatenate(list(stamps.values()))
    if min(np.diff(t))*SCALES.min() < .10:
        raise ValueError("Markers may reuse an edge")


def version():
    return [hashlib.sha256(p.read_bytes()).hexdigest() for p in (Path(__file__), SOURCE)]


def corpus(alt):
    curves,names,hashes = [],[],{}
    for r in read_csv(OUT/"inventory.csv"):
        if float(r["seconds"]) < 35:
            continue
        ch = int(r["selected_channel"]) ^ int(alt and int(r["channels"])==2)
        y = load_audio(r,ch)
        curves.append(edge_curve(envelopes(y)[0]["mid"]))
        names.append((r["id"],ch))
        hashes[r["id"]] = r["sha256"]
    return curves,names,hashes


def power(stamps,n):
    start = time.monotonic()
    _,_,(x,a) = data(BASE.parent/"fsdd_holdout",1,10)
    voices = [[carrier(w) for w in x[10*i:10*i+10]+a[10*i:10*i+10]] for i in range(6)]
    real = scan(corpus(False)[0],stamps)
    output = DEST/("edge_power_"+str(n)+".json")
    results = []
    for i in range(n):
        for nominal in (1.,.5):
            for name,y,centers,rate in stimulus(voices,stamps,i+1200,nominal):
                curve = edge_curve(envelopes(y)[0]["mid"])
                result = localize(curve,stamps,real[0],centers)
                results.append(dict(index=i,speaker=i%6,nominal=nominal,rate=rate,
                                    case=name,**result))
        if (i+1)%6==0 or i+1==n:
            stats = dict(version=version(), trials=i+1, competitor=real, records=results)
            output.write_text(json.dumps(stats,allow_nan=False)+"\n")
            clean = [r for r in results if r["case"]=="clean"]
            print(i+1,round(time.monotonic()-start,1),sum(r["localized"] for r in clean),flush=True)


def run(alt,draws):
    stamps = read_times(SOURCE)
    spacing(stamps)
    name = ("edge_alt_" if alt else "edge_selected_")+str(draws)
    curves, names, hashes = corpus(alt)
    result = assess(curves,stamps,draws,SEED,DEST/(name+".partial.json"))
    result.update(version=version(), names=names, sha256=hashes)
    (DEST/(name+".json")).write_text(json.dumps(result,allow_nan=False)+"\n")
    print(result["observed"],result["rank_combined"],result["test_rank"])


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--power",action="store_true")
    p.add_argument("--alternate",action="store_true")
    p.add_argument("--draws",type=int,default=4999)
    p.add_argument("--trials",type=int,default=120)
    args = p.parse_args()
    schedule = read_times(SOURCE)
    spacing(schedule)
    DEST.mkdir(parents=True,exist_ok=True)
    if args.power:
        power(schedule,args.trials)
    else:
        run(args.alternate,args.draws)
