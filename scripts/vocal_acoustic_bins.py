"""Fit neutral spectral bins on non-field controls and check transfer reliability.

These are engineering labels for single 30 ms spectra. They are not phonemes,
speaker labels, calls, or evidence of language. The nearest bin is retained for
audit even when a point is outside the control-distance gate. Never infer
meanings from this index. Source and event IDs stay in the private JSON.
"""
import hashlib
import json

import numpy as np

from vocal_animal_controls import BASE, catalog
from vocal_digits import inventory
from vocal_release_agreement import DEST as AGREEMENT, pair
from vocal_scan import ROOT, OUT, SR, HOP, decode
from vocal_segments import candidates, envelopes, masks, spectral_centers, time_s, WIN
from vocal_short_replays import load_audio, read_csv
from vocal_reuse_index import union, intersects
from vocal_refined_queue import DEST as QUEUE

DEST = OUT/"acoustic_bins.json"
SIZES = (4,8,16)
METHODS = ("env4","env2","spec40")


def hellinger(power):
    if power.ndim!=2 or power.shape[1]!=12 or np.any(power<0) or not np.isfinite(power).all():
        raise ValueError("Expected twelve-band nonnegative power")
    return np.sqrt(power/np.maximum(power.sum(1,keepdims=True),1e-30))


def distance(x,c):
    return ((x[:,None,:]-c[None,:,:])**2).sum(2)


def fit(x,k):
    """Farthest-first followed by Lloyd's method. Sort by spectral center."""
    x = x[np.lexsort(x.T)]
    centers = [x[np.argmin(((x-x.mean(0))**2).sum(1))]]
    nearest = np.full(len(x),np.inf)
    for _ in range(1,k):
        nearest = np.minimum(nearest,((x-centers[-1])**2).sum(1))
        if nearest.max()<1e-12:
            raise ValueError("Too few distinct control examples")
        centers.append(x[nearest.argmax()])
    c = np.stack(centers)
    for _ in range(80):
        labels = distance(x,c).argmin(1)
        upd = np.stack([x[labels==i].mean(0) for i in range(k)])
        if not np.isfinite(upd).all():
            raise ValueError("Empty bin")
        if np.max(abs(c-upd))<1e-9:
            break
        c = upd
    centroid = (c**2@np.arange(12))/(c**2).sum(1)
    return c[centroid.argsort()]


def peak_features(y):
    db,power = envelopes(y)
    primary = np.array([i for i,_ in candidates(db["mid"],4)],int)
    other = np.array([i for i,_ in candidates(db["mid"],2)],int)
    spectral = np.rint((np.array(spectral_centers(power,.4))*SR-WIN/2)/HOP).astype(int)
    return {m: (np.array([time_s(i) for i in ix]),hellinger(power[ix]))
            for m,ix in zip(METHODS,(primary,other,spectral))}


def controls():
    # Give the two control groups equal weight; exclude all animal edits.
    _,(queries,anchors) = inventory(ROOT/"controls"/"fsdd")
    samples = {"voice":[],"animal":[]}
    for y in (anchors+queries):
        # Band-limited interpolation for the 8 kHz speech examples.
        h = np.fft.rfft(y)
        h[-1] *= .5 if len(y)%2==0 else 1
        signal = np.fft.irfft(h,2*len(y))*2
        samples["voice"].append(peak_features(signal)["env4"][1])
    for r in catalog(BASE):
        if r["dataset"]=="ESC-50":
            samples["animal"].append(peak_features(decode(BASE/r["path"],0))["env4"][1])
    if len(samples["animal"])!=30:
        raise ValueError("Expected 30 animal controls")
    rng = np.random.default_rng(29107)
    joined = [np.vstack(v) for v in samples.values()]
    count = min(map(len,joined))
    keep = [x[rng.permutation(len(x))[:count]] for x in joined]
    return np.vstack(keep),count


def identify(x,c,gate):
    d = distance(x,c)
    order = d.argsort(1)
    best = order[:,0]
    first,second = np.take_along_axis(d,order[:,:2],1).T
    return best,first,second-first,first<=gate


def mask_for(name,inv,old,new):
    spans = new["tracks"][name]["spans"]
    return union([list(x) for x in old[ROOT/inv[name]["path"]]+old[name]]
                 +[w for kind,rows in spans.items() if kind!="weak" for w in rows])


def assign(times,x,c,gate,spans,duration,pad=.1):
    k = len(c)
    choices,d,margin,ok = identify(x,c,gate)
    output = []
    seq = 0
    prev = None
    for pos,t in enumerate(times):
        if t<pad or t+pad>duration or intersects(t-pad,t+pad,spans):
            prev = None
            continue
        if prev is None or t-prev>.6+1e-8 or intersects(prev,t,spans):
            seq += 1
        output.append(dict(time=float(t),run=seq,bin=int(choices[pos]),
                           label=f"AC{k:02d}-{choices[pos]+1:02d}",distance2=float(d[pos]),
                           margin2=float(margin[pos]),within=bool(ok[pos])))
        prev = float(t)
    return output


def agreement(blocks, features, c, gate, method):
    """Conditional bin agreement on one-to-one, time-paired energy peaks."""
    matched = []
    for r in blocks:
        a,b = r["a"],r["b"]
        tx,x = features[a][method]
        ty,y = features[b][method]
        ty = (ty-r["t"])/r["s"]
        i = np.where((tx>=r["lo"])&(tx<r["hi"]))[0]
        j = np.where((ty>=r["lo"])&(ty<r["hi"]))[0]
        ix,jx = pair(tx[i],ty[j])
        left = identify(x[i[ix]],c,gate)
        right = identify(y[j[jx]],c,gate)
        matched.extend(zip(left[0],right[0],left[-1]&right[-1]))
    if not matched:
        return None
    p,q,v = np.array(matched,int).T
    def rates(p,q):
        if not len(p):
            return None
        base = float(np.bincount(p,minlength=len(c))@np.bincount(q,minlength=len(c))/len(p)**2)
        return dict(n=len(p),same=int((p==q).sum()),fraction=float((p==q).mean()),marginal=base)
    return dict(all=rates(p,q),accepted=rates(p[v>0],q[v>0]))


def run():
    inv = {r["id"]:r for r in read_csv(OUT/"inventory.csv")}
    old = masks(OUT)
    new = json.loads(QUEUE.read_text())
    blocks = json.loads(AGREEMENT.read_text())["blocks"]
    x,n = controls()
    names = sorted(set(new["tracks"])|{w["b"] for w in blocks})
    features = {}
    durations = {}
    for key in names:
        r = inv[key]
        y = load_audio(r,int(r["selected_channel"]))
        features[key] = peak_features(y)
        durations[key] = len(y)/SR
    masks_by_id = {name:mask_for(name,inv,old,new) for name in new["tracks"]}
    report = dict(training_points_per_group=n, spans=masks_by_id, models={},
                  queue_hash=hashlib.sha256(QUEUE.read_bytes()).hexdigest(),
                  note="Descriptive classes learned on controls, no interpretation assigned.")
    for size in SIZES:
        c = fit(x,size)
        gate = float(np.quantile(distance(x,c).min(1),.95))
        items = {name:{method:assign(*features[name][method],c,gate,spans,durations[name])
                 for method in METHODS} for name,spans in masks_by_id.items()}
        stability = {name:agreement([w for w in blocks if w["a"]==name],features,c,gate,"env4")
                     for name in sorted({w["a"] for w in blocks})}
        report["models"][size] = dict(centers=c.tolist(),gate2=gate,tracks=items,
                                     stability=stability)
        print(size,n,[(key,len(v["env4"]),sum(e["within"] for e in v["env4"]))
                      for key,v in items.items()])
        print([(key,r["all"]) for key,r in stability.items()],flush=True)
    DEST.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")


if __name__=="__main__":
    run()
