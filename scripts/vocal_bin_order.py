"""Cross-file predictability of coarse acoustic classes, never a syntax test.

Run after vocal_acoustic_bins.py. Train on one Sierra release and evaluate
on the other, reverse the test and transfer from both to the other field
file. Whole recordings here are not independently certified sessions.
Surrogates condition on all event times, masks and labels within each run.
They do not control for every physical constraint on a sound sequence.
"""
from collections import defaultdict
import hashlib
import json
import time

import numpy as np

from vocal_acoustic_bins import DEST as SOURCE, METHODS
from vocal_scan import OUT

DEST = OUT/"bin_order.json"
SEED = 7618520
MODES = ("within", "fixed_ends", "reverse")
STATS = ("transition", "vs_repeat", "position")
A, B = "v2_05_mp3","v2_09_mp3"


def sequences(rows):
    """A low-confidence bin is retained. No silent concatenation across exclusions."""
    groups = defaultdict(list)
    for e in rows:
        groups[e["run"]].append(e["bin"])
    return [np.array(v,int) for v in groups.values() if len(v)>1]


def permute(x,n,rng,mode):
    out = np.tile(x,(n+1,1))
    if mode=="reverse":
        ix = rng.integers(2,size=n).astype(bool)
        out[1:][ix] = x[::-1]
    elif mode in ("within","fixed_ends"):
        sl = slice(1,-1) if mode=="fixed_ends" else slice(None)
        if len(x[sl])>1:
            out[1:,sl] = x[sl][rng.random((n,len(x[sl]))).argsort(axis=1)]
    else:
        raise ValueError("Unknown permutation")
    return out


def tables(seq,k,n,rng,mode):
    """One transition table and one first/middle/last table per randomization."""
    trans = np.zeros((n+1,k,k))
    pos = np.zeros((n+1,3,k))
    draw = np.arange(n+1)[:,None]
    for x in seq:
        values = permute(x,n,rng,mode)
        np.add.at(trans,(draw,values[:,:-1],values[:,1:]),1)
        if len(x)>=3:
            tags = np.ones(len(x),int)
            tags[0],tags[-1] = 0,2
            np.add.at(pos,(draw,tags,values),1)
    return trans,pos


def predict(train,test):
    """Cross-entropy improvement in bits per test event over an additive unigram.

    Transition and positional predictors shrink toward a training-only base.
    The repeat comparator uses the same marginal plus a pooled tendency to
    stay in the preceding state. No held-out counts determine parameters.
    """
    result = []
    for i,(x,y) in enumerate(zip(train,test)):
        k = x.shape[-1]
        if not x[0].sum() or not y[0].sum():
            raise ValueError("Empty training or test sample")
        dist = x.sum(1,keepdims=True)+.5
        base = dist/dist.sum(-1,keepdims=True)
        prob = (x+4*base)/(x.sum(-1,keepdims=True)+4)
        def gain(other):
            return (y*np.log2(prob/other)).sum((1,2))/y.sum((1,2))
        result.append(gain(base))
        if i==0:
            observed = x.trace(axis1=1,axis2=2)[:,None,None]
            prob_repeat = (observed+1)/(x.sum((1,2))[:,None,None]+2)
            eye = np.eye(k)[None,:,:]
            rest = base*(1-eye)
            comp = prob_repeat*eye+(1-prob_repeat)*rest/rest.sum(2,keepdims=True)
            result.append(gain(comp))
    return np.stack(result,axis=1)


def adjust(tests):
    prev = 0.
    for i,r in enumerate(sorted(tests,key=lambda w:w["tail"])):
        prev = min(1.,max(prev,(len(tests)-i)*r["tail"]))
        r["holm"] = prev


def trial(seq,k,mode,draws,seed):
    rng = np.random.default_rng(seed)
    acc = []
    while draws>0:
        n = min(draws,400)
        a,b,c = [tables(x,k,n,rng,mode) for x in seq]
        both = tuple(x+y for x,y in zip(a,b))
        scores = np.stack([predict(a,b),predict(b,a),predict(both,c)],axis=1)
        if not acc:
            acc.append(scores[:1])
        acc.append(scores[1:])
        draws -= n
    return np.concatenate(acc)


def run(draws=9999):
    started = time.monotonic()
    raw = json.loads(SOURCE.read_text())
    tests = []
    for size,model in raw["models"].items():
        tracks = model["tracks"]
        third, = [k for k in tracks if k.startswith("field_")]
        for j,method in enumerate(METHODS):
            seq = [sequences(tracks[k][method]) for k in (A,B,third)]
            for i,mode in enumerate(MODES):
                scores = trial(seq,int(size),mode,draws,[SEED,j,i])
                for t,target in enumerate((B,A,third)):
                    for h,metric in enumerate(STATS):
                        if mode=="fixed_ends" and metric=="position":
                            continue
                        x = scores[:,t,h]
                        tail = int((x>=x[0]-1e-10).sum())/len(x)
                        n = sum((len(v)-1 if h!=2 else len(v) if len(v)>=3 else 0)
                                for v in seq[[1,0,2][t]])
                        tests.append(dict(size=int(size), detector=method, null=mode,
                                          target=target, metric=metric, n=n, bits=float(x[0]),
                                          median_null=float(np.median(x[1:])), tail=tail))
            print(size,method,len(tests),round(time.monotonic()-started,2),flush=True)
    adjust(tests)
    report = dict(tests=tests,draws=draws,seed=SEED,source_hash=hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
                  limitations="Conditional tests on engineering labels. No independent-session claim.")
    DEST.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print("smallest adjusted",min(tests,key=lambda w:w["holm"]))


if __name__=="__main__":
    run()
