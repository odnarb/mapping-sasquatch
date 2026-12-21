"""Test an external schedule against all feasible source clocks.

Private input source_schedules/berry_i.csv from the public Berry Tape I
sample at https://www.nabigfootsearch.com/bigfootlanguage.html. Include
the 37 unambiguous minute:second rows only, in order. Columns seconds,group.
Use groups whistle,burst1,burst2,burst3,observer,tail with 2,10,6,8,2,9
markers. No transcript or suggested words needed. The central 24 onsets
select the location. The other 13 are evaluated without moving that fit.

Run OPENBLAS_NUM_THREADS=1 python -B scripts/vocal_clock_search.py.
The gap-shuffle comparison repeats the entire selection for every draw.
Gap order is not generally exchangeable. These ranks are sensitivity checks,
not proofs of timing correspondence, transcription or source identity.
"""
import argparse
import hashlib
import json
from pathlib import Path
import time

import numpy as np

from vocal_scan import OUT
from vocal_segments import envelopes
from vocal_short_replays import load_audio, read_csv

SEED = 1221093
SOURCE = OUT/"source_schedules/berry_i.csv"
DEST = OUT/"clock_search"
GROUPS = {"whistle":2,"burst1":10,"burst2":6,"burst3":8,"observer":2,"tail":9}
TRAIN = ("burst1","burst2","burst3")
TEST = ("whistle","observer","tail")
SCALES = np.array([1.,.5])[:,None]*np.linspace(.98,1.02,17)
STEP = 2  # two 10 ms steps


def read_times(path):
    entries = read_csv(path)
    times = np.array([float(r["seconds"]) for r in entries])
    names = [r["group"] for r in entries]
    if names != [k for k,n in GROUPS.items() for _ in range(n)]:
        raise ValueError("Unexpected groups")
    if not np.isfinite(times).all() or times[0] <= 0 or min(np.diff(times)) <= 0:
        raise ValueError("Check schedule order")
    return {k:times[np.array(names)==k] for k in GROUPS}


def onset(db):
    """Positive midband rise from preceding 150 ms to a nearby peak.

    The contrast saturates at 12 dB, excluding peaks below -75 dBFS.
    Tracks get the identical scale, without fitting track-level thresholds.
    """
    out = np.zeros(len(db), dtype=np.float32)
    if len(db)<40:
        return out
    frames = np.lib.stride_tricks.sliding_window_view(db,40)
    before = frames[:,:15].mean(1)
    after = frames[:,18:36].max(1)
    out[21:21+len(frames)] = np.where(after > -75, np.clip((after-before)/12,0,1),0)
    return out


def shuffle_gaps(stamps, rng):
    """Keep each burst's start, end, number of events and gap multiset."""
    return np.concatenate([v[:1]+np.r_[0,np.cumsum(rng.permutation(np.diff(v)))]
                           for v in (stamps[k] for k in TRAIN)])


def grid(curves, stamps, scale):
    """Each fit must contain the full schedule plus a 210 ms margin at each edge."""
    anchor = stamps["whistle"][0]
    whole = stamps["tail"][-1]-anchor
    offset = round(whole*scale*100)
    index = []
    for i,c in enumerate(curves):
        stop = len(c)-offset-21
        if stop>21:
            index.append((i, len(index), (stop-21+STEP-1)//STEP))
    return [(i,n) for i,_,n in index]


def fit(curves, stamps, training, grids, scales=SCALES):
    """Score each time marker once. Rectangular search, one best per clock family."""
    anchor = stamps["whistle"][0]
    outcomes = []
    for group, layouts in zip(scales,grids):
        winner = None
        for rate, layout in zip(group,layouts):
            offsets = np.rint((training-anchor)*rate*100).astype(int)
            for i,n in layout:
                c = curves[i]
                score = np.zeros(n,dtype=np.float32)
                for j in offsets:
                    score += c[21+j:21+j+n*STEP:STEP]
                pos = int(score.argmax())
                value = float(score[pos])/len(training)
                if winner is None or value>winner[0]:
                    winner = (value, i, 21+STEP*pos, float(rate))
        if winner is None:
            raise ValueError("No track covers the complete schedule")
        outcomes.append(winner)
    return outcomes


def held(curves, stamps, candidate):
    value,i,first,rate = candidate
    out = {}
    for k in TEST:
        idx = first+np.rint((stamps[k]-stamps["whistle"][0])*rate*100).astype(int)
        out[k] = curves[i][idx].astype(float).tolist()
    return out


def assess(curves, stamps, draws, seed, path=None, scales=SCALES):
    rng = np.random.default_rng(seed)
    grids = [[grid(curves,stamps,rate) for rate in group] for group in scales]
    offsets = sum(n for rows in grids for layout in rows for i,n in layout)
    train = np.concatenate([stamps[k] for k in TRAIN])
    best = fit(curves,stamps,train,grids,scales)
    primary = int(np.argmax([k[0] for k in best]))
    out = dict(placements=offsets, observed=best, primary=primary, held=[held(curves,stamps,x) for x in best],
               seed=seed, null=[])
    def results():
        null = np.asarray(out["null"])
        if not len(null):
            return
        allfits = null[:,:,0]
        out["rank_by_scale"] = [1+int((row >= v[0]-1e-6).sum()) for row,v in zip(allfits.T,best)]
        out["rank_combined"] = 1+int((allfits.max(1) >= best[primary][0]-1e-6).sum())
        check = np.mean(sum(out["held"][primary].values(),[]))
        out["test_score"] = float(check)
        view = null[np.arange(len(null)),allfits.argmax(1),1]
        out["test_rank"] = 1+int((view >= check-1e-6).sum())
        out["null_best_median"] = float(np.median(allfits.max(1)))
        out["null_test_median"] = float(np.median(view))
    for index in range(draws):
        matched = fit(curves,stamps,shuffle_gaps(stamps,rng),grids,scales)
        out["null"].append([[s[0],float(np.mean(sum(held(curves,stamps,s).values(),[])))] for s in matched])
        if path and (index+1)%100==0:
            results()
            print(index+1, out["rank_combined"],out["test_rank"],round(time.monotonic(),1),flush=True)
            path.write_text(json.dumps(out,allow_nan=False)+"\n")
    results()
    return out


def run(draws, alt, seed):
    stamps = read_times(SOURCE)
    DEST.mkdir(parents=True,exist_ok=True)
    name = ("alternate" if alt else "selected")+f"_{draws}_{seed}"
    curves,names,hashes = [],[],{}
    for r in read_csv(OUT/"inventory.csv"):
        if float(r["seconds"]) < 35:
            continue
        ch = int(r["selected_channel"]) ^ int(alt and int(r["channels"])==2)
        y = load_audio(r,ch)
        mid = envelopes(y)[0]["mid"]
        curves.append(onset(mid))
        names.append((r["id"],ch))
        hashes[r["id"]] = r["sha256"]
    print("Ready",name,len(names),round(time.monotonic(),1),flush=True)
    out = assess(curves,stamps,draws,seed,DEST/(name+".partial.json"))
    out.update(names=names,sha256=hashes,clock_sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
               code_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    (DEST/(name+".json")).write_text(json.dumps(out,allow_nan=False)+"\n")
    print({k:v for k,v in out.items() if k not in ("null","held","sha256")})


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--draws",type=int,default=4999)
    p.add_argument("--alternate",action="store_true")
    p.add_argument("--seed",type=int,default=SEED)
    args = p.parse_args()
    run(args.draws,args.alternate,args.seed)
