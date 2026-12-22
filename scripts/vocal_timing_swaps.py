"""Fixed-count legal-color sensitivity for GAP without a fixed pair partition.

Run python -B scripts/vocal_timing_swaps.py. GAP credit, timing extraction,
license and private use as in vocal_timing_skeptic.py: Braley and Murray
(2018), https://sites.google.com/view/gap-corpus/home, CC BY-NC 4.0,
https://creativecommons.org/licenses/by-nc/4.0/. No labels are exported.

Conditional null: every feasible labeling with the observed per-speaker
event totals has equal probability. Propose a uniformly random pair of
events and exchange labels if legal. This kernel is symmetric, since the
reverse proposal has the same probability. Rejected proposals stay put.
For a test, take d steps from observation X to ancestor A. Under the null,
P(X=x | A=a) = K^d(a,x) by reversibility. Draw independent paths of the
same length from A. This gives an exchangeable rank test without claiming
the simulated mean is the global stationary expectation. A short path or
disconnected state space may reduce power. These are exploratory choices.
"""
import argparse
import json

import numpy as np

from vocal_scan import OUT
from vocal_timing_color import KEYS, distribution, pairs, measures
from vocal_timing_skeptic import SHA, read_gap, validate

DEST = OUT/"timing_swaps.json"
SEED = 209120
SWEEPS = (1, 4)


def neighbors(a,b):
    """Overlapping half-open intervals. Padding points to a sentinel column."""
    validate(a,b)
    graph = (a[:,None]<b[None,:]) & (a[None,:]<b[:,None])
    np.fill_diagonal(graph,False)
    index = np.full((len(a),int(graph.sum(1).max())),len(a),dtype=int)
    for i,row in enumerate(graph):
        index[i,:row.sum()] = np.flatnonzero(row)
    return index


def exchange(states, graph, i, j):
    """One involutive proposal per row. The final column stores -1."""
    ids = np.arange(len(states))
    left = states[ids,i]
    right = states[ids,j]
    ni,nj = graph[i], graph[j]
    # If the pair shares an edge, each endpoint's OLD color is removed
    # simultaneously. Other neighbors must not carry the incoming color.
    collide_i = (states[ids[:,None],ni]==right[:,None]) & (ni!=j[:,None])
    collide_j = (states[ids[:,None],nj]==left[:,None]) & (nj!=i[:,None])
    accept = (left!=right) & ~collide_i.any(1) & ~collide_j.any(1)
    states[ids[accept],i[accept]] = right[accept]
    states[ids[accept],j[accept]] = left[accept]
    return accept


def paths(start, graph, n, steps, rng):
    states = np.tile(np.r_[start,-1],(n,1))
    changed = np.zeros(n,dtype=int)
    for _ in range(steps):
        i,j = rng.integers(len(start),size=(2,n))
        changed += exchange(states,graph,i,j)
    return states[:,:-1],changed


def sample(a,b,labels,draws,sweeps,rng):
    if draws<1 or sweeps<1 or labels.shape!=a.shape or np.any(labels<0):
        raise ValueError("Need nonnegative labels, positive draws and path length")
    graph = neighbors(a,b)
    if np.any(np.r_[labels,-1][graph]==labels[:,None]):
        raise ValueError("Observed assignment contains a within-speaker overlap")
    n = len(a)*sweeps
    ancestor,_ = paths(labels,graph,1,n,rng)
    children,moves = paths(ancestor[0],graph,draws,n,rng)
    for label in np.unique(labels):
        if np.any((children==label).sum(1)!=np.sum(labels==label)):
            raise ArithmeticError("Quota changed")
    return children,dict(steps=n, accepted_fraction=float(moves.mean()/n),
                         changed_fraction=float(np.mean(children!=labels)))


def report(v):
    avg = np.mean(v,axis=0)
    summary = {k:distribution(avg[1:,j],avg[0,j]) for j,k in enumerate(KEYS)}
    plus = avg[:,2]+avg[:,3]
    summary["post_plus_tie_minus_pre"] = distribution(plus[1:],plus[0])
    return dict(observed=avg[0].tolist(), simulation=summary)


def run(draws):
    groups = read_gap()
    diagnostics = {}
    for sweeps in SWEEPS:
        rows,scores = {},[]
        for meeting,(a,b,labels) in sorted(groups.items()):
            rng = np.random.default_rng([SEED,sweeps,meeting])
            states, audit = sample(a,b,labels,draws,sweeps,rng)
            values = measures(pairs(a,b,int(b.max())+1), np.vstack((labels,states)))
            scores.append(values)
            rows[meeting] = dict(audit, speakers=len(np.unique(labels)),
                                 timing=report([values]))
        macro = report(scores)
        diagnostics[sweeps] = dict(macro=macro,meetings=rows,
                                   mean_changed=float(np.mean([v["changed_fraction"]
                                                                for v in rows.values()])))
        print(sweeps, macro["simulation"]["post_minus_pre"],
              diagnostics[sweeps]["mean_changed"], flush=True)
    obj = dict(seed=SEED, draws=draws, source_sha256=SHA, metrics=KEYS,results=diagnostics,
               limits="One shared ancestor per meeting and path length. Conditional "
                      "rank test under uniform legal assignments with fixed event counts. "
                      "Simulations are not independent stationary draws. Multiple "
                      "exploratory sensitivities. No inference about intent.")
    DEST.parent.mkdir(parents=True,exist_ok=True)
    DEST.write_text(json.dumps(obj,indent=2,allow_nan=False)+"\n", encoding="utf8")


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--draws",type=int,default=999)
    run(p.parse_args().draws)
