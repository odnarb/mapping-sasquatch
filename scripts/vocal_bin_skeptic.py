"""Independent audit of the exploratory acoustic-bin transition screen.

Run after vocal_acoustic_bins.py and vocal_bin_order.py. Reconstruct run-
wise transition tables with flattened pair counts, using the original RNG
order only to replicate the reported Monte Carlo ranks. Examine influence
and negative controls; these are post-selection diagnostics. Never treat
single-frame labels as words or independent transitions as guaranteed.
"""
import hashlib
import json

import numpy as np

from vocal_scan import OUT

SOURCE = OUT/"acoustic_bins.json"
ORDER = OUT/"bin_order.json"
QUEUE = OUT/"refined_queue.json"
DEST = OUT/"bin_skeptic.json"
A, B = "v2_05_mp3", "v2_09_mp3"
K = 8


def sequences(events, spans=(), gated=False):
    """Break the sequence at each removed event. Do not bridge gaps."""
    out, prev = [], None
    for row in events:
        t = row["time"]
        if ((gated and not row["within"]) or
                any(t-.1 < b-1e-7 and t+.1 > a+1e-7 for a,b in spans)):
            prev = None
            continue
        if prev != row["run"]:
            out.append([])
        out[-1].append(row["bin"])
        prev = row["run"]
    return [np.asarray(x, dtype=int) for x in out if len(x) > 1]


def read_groups(bins, method, excluded=None, gated=False):
    tracks = bins["models"][str(K)]["tracks"]
    third, = [k for k in tracks if k.startswith("field_")]
    return [sequences(tracks[name][method], (excluded or {}).get(name,()), gated)
            for name in (A, B, third)]


def counts(x, k=K):
    """A matrix of integer sequences gives one histogram per row."""
    if x.ndim != 2 or x.shape[1] < 2 or x.min() < 0 or x.max() >= k:
        raise ValueError("Need rows of valid labels")
    code = x[:, :-1]*k+x[:, 1:]+k*k*np.arange(len(x))[:, None]
    return np.bincount(code.ravel(), minlength=len(x)*k*k).reshape(-1, k, k)


def observed(runs, k=K):
    return sum((counts(r[None, :], k)[0] for r in runs), np.zeros((k,k), int))


def information(x, y):
    """Cellwise log likelihood gain over the prior and repeat-only baseline."""
    if (x.shape != y.shape or x.ndim < 2 or x.shape[-1] != x.shape[-2]
            or np.any(x.sum((-2,-1)) <= 0) or np.any(y.sum((-2,-1)) <= 0)):
        raise ValueError("Need paired nonempty transition tables")
    total = x.sum((-2,-1), keepdims=True)
    k = x.shape[-1]
    base = (x.sum(-2, keepdims=True)+.5)/(total+k*.5)
    conditional = (x+4*base)/(x.sum(-1,keepdims=True)+4)
    stay = (np.trace(x, axis1=-2, axis2=-1)[...,None,None]+1)/(total+2)
    repeat = np.where(np.eye(k,dtype=bool), stay, (1-stay)*base/(1-base.swapaxes(-2,-1)))
    return y*np.log2(conditional/base), y*np.log2(conditional/repeat)


def gains(x, y):
    a, b = information(x, y)
    return np.stack((a.sum((-2,-1)), b.sum((-2,-1))), axis=-1)/y.sum((-2,-1))[...,None]


def scores(a, b, c):
    return np.stack((gains(a,b), gains(b,a), gains(a+b,c)), axis=1)


def randomized(seq, mode, n, rng, k=K):
    """Preserve the published order of RNG requests, not its table algorithm."""
    hist = np.zeros((n,k,k), dtype=int)
    for segment in seq:
        m = len(segment)
        if mode == "reverse":
            flip = rng.integers(0, 2, size=n).astype(bool)
            x = np.where(flip[:,None], segment[::-1], segment)
        else:
            if mode not in ("within","fixed_ends"):
                raise ValueError("Unknown null")
            x = np.repeat(segment[None,:], n, axis=0)
            trim = int(mode == "fixed_ends")
            mid = segment[trim:m-trim]
            if len(mid)>1:
                keys = rng.random((n,len(mid)))
                x[:,trim:m-trim] = mid[np.argsort(keys,axis=1)]
        hist += counts(x, k)
    return hist


def replay(groups, mode, seed, draws):
    rng = np.random.default_rng(seed)
    test = scores(*(observed(group)[None] for group in groups))[0]
    null = []
    for i in range(0, draws, 400):
        m = min(400,draws-i)
        null.append(scores(*(randomized(seq,mode,m,rng) for seq in groups)))
    bank = np.concatenate(null)
    return dict(bits=test.tolist(), median_null=np.median(bank,axis=0).tolist(),
                tail=((1+(bank>=test[None]-1e-10).sum(0))/(draws+1)).tolist())


def influence(groups):
    x, y = [observed(g) for g in groups[:2]]
    a, b = information(x, y)
    return dict(train=x.tolist(), test=y.tolist(), contributions=a.tolist(),
                repeat_contributions=b.tolist(), gains=gains(x,y).tolist(),
                same_bits=float(np.trace(a)), cross_bits=float(a.sum()-np.trace(a)),
                omit_training_run=[gains(x-counts(r[None])[0],y).tolist() for r in groups[0]])


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run():
    bins = json.loads(SOURCE.read_text())
    report = json.loads(ORDER.read_text())
    if digest(SOURCE)!=report["source_hash"] or digest(QUEUE)!=bins["queue_hash"]:
        raise ValueError("Stale bin analysis")
    weak = {k:t["spans"]["weak"] for k,t in json.loads(QUEUE.read_text())["tracks"].items()}
    methods, modes = ("env4","env2","spec40"), ("within","fixed_ends","reverse")
    ranks = {}
    for method, mode in (("spec40","fixed_ends"), ("spec40","reverse"),
                         ("env2","within"), ("env4","within")):
        seed = [report["seed"],methods.index(method),modes.index(mode)]
        r = replay(read_groups(bins,method),mode,seed,report["draws"])
        for row in report["tests"]:
            if ((row["size"],row["detector"],row["null"]) != (K,method,mode)
                    or row["metric"]=="position"):
                continue
            i = {A:1,B:0}.get(row["target"],2)
            j = int(row["metric"]=="vs_repeat")
            for k in ("bits","median_null","tail"):
                if abs(row[k]-r[k][i][j])>1e-9:
                    raise ValueError("Could not reproduce "+k)
        ranks[method+"_"+mode] = r
    ordered = sorted(report["tests"], key=lambda x:x["tail"])
    upper = 0.
    for i, row in enumerate(ordered):
        upper = max(upper, min(1., (len(ordered)-i)*row["tail"]))
        if abs(row["holm"]-upper)>1e-12:
            raise ValueError("Adjustment disagrees")
    cases = {}
    for key, exclusions, gated in (("original",None,False), ("weak",weak,False),
                                   ("gated",None,True), ("weak_gated",weak,True)):
        groups = read_groups(bins,"spec40", exclusions, gated)
        cases[key] = influence(groups)
        print(key, cases[key]["gains"], flush=True)
    obj = dict(source_hash=digest(SOURCE), order_hash=digest(ORDER),
               holm_count=len(ordered), min_tail=ordered[0]["tail"], min_holm=ordered[0]["holm"],
               replications=ranks, sensitivity=cases,
               limits="Same inputs and random streams, independent counting and "
                      "scoring implementation. Sensitivities follow selection.")
    DEST.write_text(json.dumps(obj,allow_nan=False,indent=2)+"\n", encoding="utf8")


if __name__=="__main__":
    run()
