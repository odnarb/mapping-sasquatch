"""Hold endpoints, per-bin totals and per-bin self-edges fixed within each run.

The test asks whether the order of switches adds predictive value beyond
these constraints. The null is uniform across legal run-label arrangements.
Any arrangement has the same number of expansions to the original symbol
counts and self-edges (per-label positive compositions). It also has the
same probability under a homogeneous repeat model with a shared switch
destination distribution renormalized to exclude the current label.
The neutral bins are acoustic summaries, not established phonetic units.
"""
import argparse
from bisect import bisect_right
from collections import Counter
from functools import lru_cache
import hashlib
from itertools import groupby
import json
from pathlib import Path
import random
import time

import numpy as np
import vocal_bin_order as source
from vocal_scan import OUT


def labels(x):
    return tuple(int(v) for v, _ in groupby(x))


def edges(x, k):
    out = np.zeros((k,k), np.int32)
    for i,j in zip(x,x[1:]):
        if i != j:
            out[i,j] += 1
    return out


class FixedRuns:
    """Exact completion counts with sampling by integer rank, no MCMC."""
    def __init__(self, seq):
        self.seq = labels(seq)
        if not self.seq or min(self.seq)<0:
            raise ValueError("Nonnegative labels required")
        self.first = self.seq[0]
        self.last = self.seq[-1]
        self.vocabulary = tuple(sorted(set(self.seq)))
        counts = Counter(self.seq[1:-1])
        self.initial = tuple(counts[v] for v in self.vocabulary)

        @lru_cache(maxsize=None)
        def children(last, counts):
            if not any(counts):
                return int(last != self.last or len(self.seq)==1),(),()
            choices, totals = [], []
            size = 0
            for j,(v,n) in enumerate(zip(self.vocabulary,counts)):
                if n and v != last:
                    after = counts[:j]+(n-1,)+counts[j+1:]
                    weight = children(v,after)[0]
                    if weight:
                        size += weight
                        totals.append(size)
                        choices.append((v,after))
            return size, tuple(totals), tuple(choices)
        self.children = children
        self.size = children(self.first,self.initial)[0]
        if not self.size:
            raise ValueError("Impossible sequence")

    def unrank(self, rank):
        if rank<0 or rank>=self.size:
            raise ValueError("Unknown arrangement")
        last, counts = self.first, self.initial
        result = [last]
        for _ in range(len(self.seq)-2):
            _, ends, choices = self.children(last,counts)
            i = bisect_right(ends,rank)
            if i:
                rank -= ends[i-1]
            last, counts = choices[i]
            result.append(last)
        if len(self.seq)>1:
            result.append(self.last)
        return tuple(result)


def switch_weights(x):
    """Conditional destination weights using a half count per outcome."""
    arrivals = x.sum(axis=0)+.5
    departures = x.sum(axis=1)
    w = arrivals/arrivals.sum()
    for _ in range(10000):
        exposure = departures/(1-w)
        denom = .5*len(x) + exposure.sum()-exposure
        if np.max(abs(1-w*denom/arrivals)) < 1e-9:
            return w
        w = arrivals/denom
        w /= w.sum()
    raise ArithmeticError("Failed conditional choice convergence")


def baseline(x):
    if x.ndim != 2 or x.shape[0]!=x.shape[1] or np.any(x.diagonal()):
        raise ValueError("Expected a square switch count table")
    w = switch_weights(x)
    available = (1-np.eye(len(x)))*w
    return available/available.sum(axis=1,keepdims=True)


def score(train,test,base):
    # Endpoint and run counts fix arrival and departure marginals exactly.
    # Fit the conditional-choice comparator once on each observed training set.
    prior = 4*base
    alt = (train+prior)/(train.sum(axis=-1,keepdims=True)+4)
    eye = np.eye(len(base))
    ratio = np.log2((alt+eye)/(base+eye))
    return (test*ratio).sum(axis=(-1,-2))/np.maximum(1,test.sum(axis=(-1,-2)))


class Sample:
    def __init__(self, seqs, k, seed):
        self.rng = random.Random(seed)
        self.k = k
        self.rows = []
        self.observed = np.zeros((k,k),int)
        self.support = []
        self.constant = self.observed.copy()
        for x in seqs:
            law = FixedRuns(x)
            orig = edges(law.seq,k)
            self.observed += orig
            if law.size <= 4096:
                tables = np.stack([edges(law.unrank(i),k) for i in range(law.size)])
                movable = bool(np.any(tables!=orig))
                if movable:
                    self.rows.append((law,tables))
                else:
                    self.constant += orig
            else:
                # Many distinct sequences can still share one transition table.
                # Avoid claiming mobility when only the order count is known.
                movable = None
                self.rows.append((law,None))
            self.support.append(dict(events=len(x),runs=len(law.seq),
                                     arrangements=law.size,movable=movable))

    def draw(self,n):
        mat = np.broadcast_to(self.constant,(n,self.k,self.k)).copy()
        for law,tables in self.rows:
            if tables is not None:
                idx = [self.rng.randrange(law.size) for _ in range(n)]
                mat += tables[idx]
            else:
                values = np.array([law.unrank(self.rng.randrange(law.size)) for _ in range(n)])
                np.add.at(mat,(np.arange(n)[:,None],values[:,:-1],values[:,1:]),1)
        return mat


def study(seqs,k,draws,seed,chunk=1000):
    if draws<1 or chunk<1:
        raise ValueError("Need positive number of draws and batch size")
    groups = [Sample(seq,k,seed+i) for i,seq in enumerate(seqs)]
    def directions(tables):
        a,b,c = tables
        return ((a,b),(b,a),(a+b,c))
    actual = directions([g.observed for g in groups])
    compare = [baseline(a) for a,b in actual]
    results = np.zeros((draws,3,2))
    for start in range(0,draws,chunk):
        dest = results[start:start+chunk]
        for j,(a,b) in enumerate(directions([g.draw(len(dest)) for g in groups])):
            dest[:,j,0] = score(a,b,compare[j])
            dest[:,j,1] = score(actual[j][0],b,compare[j])
    out = []
    for j,(a,b) in enumerate(actual):
        gain = float(score(a,b,compare[j]))
        for index,rule in enumerate(("both","target_only")):
            draws_ = results[:,j,index]
            same = int((np.abs(draws_-gain)<=1e-10).sum())
            better = int((draws_>gain+1e-10).sum())
            out.append(dict(direction=j,mode=rule,train_switches=int(a.sum()),
                            target_switches=int(b.sum()),bits_per_switch=gain,
                            median=float(np.median(draws_)),ties=same,better=better,
                            tail=(better+same+1)/(draws+1)))
    return out,[g.support for g in groups]


def run(draws,seed,dest):
    raw = json.loads(source.SOURCE.read_text())
    results,support = [],[]
    started = time.monotonic()
    for k,model in raw["models"].items():
        tracks = model["tracks"]
        third, = [key for key in tracks if key.startswith("field_")]
        for m,method in enumerate(source.METHODS):
            seqs = [source.sequences(tracks[name][method]) for name in (source.A,source.B,third)]
            score_rows,check = study(seqs,int(k),draws,seed+int(k)*100+m*10)
            for row in score_rows:
                row.update(size=int(k),method=method,target=(source.B,source.A,third)[row["direction"]])
            support.append(dict(size=int(k),method=method,runs=check))
            results.extend(score_rows)
            print(k,method,round(time.monotonic()-started,2),
                  min(q["tail"] for q in score_rows),flush=True)
    source.adjust(results)
    report = dict(source_sha256=hashlib.sha256(source.SOURCE.read_bytes()).hexdigest(),
                  draws=draws,seed=seed,tests=results,support=support,
                  scope="Exploratory, 54-test Holm family. Preserves endpoints and number of repeats per label. Counts are acoustic switches. No session independence assumed.")
    dest.parent.mkdir(exist_ok=True,parents=True)
    dest.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(min(results,key=lambda q:q["tail"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--draws",type=int,default=99999)
    parser.add_argument("--seed",type=int,default=453279)
    parser.add_argument("--output",type=Path,default=OUT/"switch_order.json")
    args = parser.parse_args()
    run(args.draws,args.seed,args.output)
