"""Legal hidden-speaker timing nulls for the GAP meeting control.

Run python -B scripts/vocal_timing_color.py. Input as in vocal_timing_skeptic:
Braley & Murray, Group Affect and Performance (GAP) Corpus, GIFT 2018,
https://sites.google.com/view/gap-corpus/home, CC BY-NC 4.0
https://creativecommons.org/licenses/by-nc/4.0/. Uses only attributed private
timings. Excludes one zero-length row and computes new aggregate statistics.
No speaker assignments are written.

Condition on positive half-open intervals, their order, and the number of
active speakers per meeting. The first model uses no voice labels otherwise.
The other models preserve exact speaker event counts but also condition on
partitions of the observed speakers into pairs. Fixed partitions are exact
conditional models. Mixing pairings is a descriptive sensitivity, not
uniform sampling over all fixed-count global assignments.
"""
import argparse
from itertools import combinations
import json
import math

import numpy as np

from vocal_scan import OUT
from vocal_timing_skeptic import SHA, read_gap, validate

DEST = OUT/"timing_color.json"
SEED = 201779
KEYS = ("post","pre","tie","post_minus_pre")
WIDTH = 5


def active_sets(a,b):
    validate(a,b)
    return [np.flatnonzero(b[:i]>t) for i,t in enumerate(a)]


def equality(a,b,k):
    """Exact marginal probability of equal labels under uniform legal colorings.

    At each onset all active intervals are a clique. Every partial assignment
    has exactly k minus clique size extensions. Conditional on earlier draws,
    the label of interval i is available precisely if no active event uses it.
    Those events have distinct labels, so add their co-label probabilities.
    Inclusion-exclusion conditions the result on using every one of k labels.
    """
    active = active_sets(a,b)
    first = max(map(len,active))+1
    if not first<=k<=len(a):
        raise ValueError("Impossible palette size")
    weights = []
    for size in range(first,k+1):
        pairs = np.eye(len(a))
        count = 1
        for j,live in enumerate(active):
            free = size-len(live)
            pairs[:j,j] = (1-pairs[:j,live].sum(1))/free
            pairs[j,:j] = pairs[:j,j]
            count *= free
        weights.append((pairs,(-1)**(k-size)*math.comb(k,size)*count))
    denom = sum(w for _,w in weights)
    result = sum(matrix*(w/denom) for matrix,w in weights)
    if np.min(result)<-1e-10 or np.max(result)>1+1e-10:
        raise ArithmeticError("Invalid equality probabilities")
    return result.clip(0.,1.),denom


def uniform(a,b,k,n,rng):
    """Independent uniform proper colorings, rejecting any unused label."""
    active = active_sets(a,b)
    if n<1 or not 1+max(map(len,active))<=k<=min(4,len(a)):
        raise ValueError("Need a feasible GAP palette with at most four speakers")
    choices = np.zeros((1<<k,k),dtype=int)
    for mask in range(1<<k):
        free = [i for i in range(k) if not (mask&(1<<i))]
        choices[mask,:len(free)] = free
    accepted = []
    left = n
    while left:
        states = np.empty((left,len(a)),dtype=np.int8)
        for j,live in enumerate(active):
            taken = np.sum(1<<states[:,live],axis=1)
            rank = rng.integers(k-len(live),size=left)
            states[:,j] = choices[taken,rank]
        ok = np.bitwise_or.reduce(1<<states,axis=1)==(1<<k)-1
        accepted.append(states[ok])
        left -= int(ok.sum())
    return np.concatenate(accepted)


def pairings(k):
    """Every partition into unordered pairs and at most one singleton."""
    if k not in (2,3,4):
        raise ValueError("Expected two to four speakers")
    if k<4:
        return [(q,) for q in combinations(range(k),2)]
    return [((0,i),tuple(j for j in range(1,k) if j!=i)) for i in range(1,k)]


def flip_probabilities(left, right):
    """Dynamic program over the number of first-label events still required.

    A connected component of a two-label interval graph has exactly two
    orientations. Count admissible suffix orientations with Python integers.
    A flip exchanges the numbers of first- and second-label events.
    """
    if len(left)!=len(right) or np.any(left<0) or np.any(right<0):
        raise ValueError("Invalid component counts")
    target = int(sum(left))
    suffix = [1]+[0]*target
    probs = np.zeros((len(left),target+1))
    for j in reversed(range(len(left))):
        a,b = int(left[j]), int(right[j])
        ways = []
        for total in range(target+1):
            stay = suffix[total-a] if total>=a else 0
            flip = suffix[total-b] if total>=b else 0
            ways.append(stay+flip)
            if stay+flip:
                probs[j,total] = flip/(stay+flip)
        suffix = ways
    return probs, suffix[target]


def flip_pair(a,b,labels,pair,n,rng):
    """Condition on exact label counts and membership of this speaker pair."""
    i,j = pair
    keep = np.flatnonzero((labels==i)|(labels==j))
    if not len(keep):
        raise ValueError("Empty speaker pair")
    end = np.maximum.accumulate(b[keep])
    component = np.cumsum(np.r_[0,a[keep[1:]]>=end[:-1]])
    total = int(component[-1])+1
    left = np.bincount(component[labels[keep]==i],minlength=total)
    right = np.bincount(component[labels[keep]==j],minlength=total)
    probs, count = flip_probabilities(left,right)
    remaining = np.full(n,left.sum(),dtype=int)
    flip = np.empty((n,total),dtype=bool)
    for c in range(total):
        change = rng.random(n)<probs[c,remaining]
        remaining -= np.where(change,right[c],left[c])
        flip[:,c] = change
    if np.any(remaining):
        raise ArithmeticError("Lost event-count constraint")
    values = np.where(flip[:,component],i+j-labels[keep],labels[keep])
    return keep,values,count


def balanced(a,b,labels,n,rng,fixed=None):
    """Fixed or random pairing, then conditional exact-count flips in each pair."""
    validate(a,b)
    k = len(np.unique(labels))
    if not np.array_equal(np.unique(labels),np.arange(k)):
        raise ValueError("Need contiguous speaker codes")
    for key in range(k):
        if np.any(a[labels==key][1:]<b[labels==key][:-1]):
            raise ValueError("Within-speaker overlap")
    plans = pairings(k)
    plan = (rng.integers(len(plans),size=n) if fixed is None
            else np.full(n,fixed%len(plans),dtype=int))
    states = np.tile(labels,(n,1))
    sizes = []
    for idx,pairs in enumerate(plans):
        rows = np.flatnonzero(plan==idx)
        count = 1
        for pair in pairs:
            ix,values,ways = flip_pair(a,b,labels,pair,len(rows),rng)
            states[np.ix_(rows,ix)] = values
            count *= ways
        sizes.append(math.log2(count))
    return states,sizes


def pairs(a,b,period):
    """All distinct ordered event pairs in the registered circular lag windows."""
    if period<=2*WIDTH or period<=b.max():
        raise ValueError("Invalid circular period")
    gap = (a[None,:]-b[:,None])%period
    different = ~np.eye(len(a),dtype=bool)
    masks = ((gap>=1)&(gap<=WIDTH), gap>=period-WIDTH, gap==0)
    return [np.nonzero(m & different) for m in masks]


def expected(ix,same):
    v = [float(np.sum(1.-same[i,j])/len(same)) for i,j in ix]
    return np.array(v+[v[0]-v[1]])


def measures(ix,states):
    v = [(states[:,i]!=states[:,j]).sum(1)/states.shape[1] for i,j in ix]
    return np.stack(v+[v[0]-v[1]],axis=-1)


def examine(a,b,labels,period):
    ix = pairs(a,b,period)
    p,n = equality(a,b,len(np.unique(labels)))
    return dict(observed=measures(ix,labels[None,:])[0].tolist(),
                exact=expected(ix,p).tolist(),
                all_distinct_events=expected(ix,np.eye(len(a))).tolist(),
                log2_assignments=math.log2(n))


def clipping(a,b,advance):
    """Synthetic censoring at (or one tick before) the next distinct onset."""
    if advance<0:
        raise ValueError("Negative endpoint advance")
    nxt = np.r_[a,b.max()+advance][np.searchsorted(a,a,side="right")]
    return np.minimum(b,np.maximum(a+1,nxt-advance))


def distribution(x,observed):
    ge = int((x>=observed-1e-12).sum())
    return dict(mean=float(x.mean()), sd=float(x.std()),
                quantiles_025_50_975=np.quantile(x,[.025,.5,.975]).tolist(),
                draws_at_least=ge, upper_rank=(ge+1)/(len(x)+1))


def run(draws):
    if draws<1:
        raise ValueError("Need positive number of simulations")
    stats = {}
    values = {"uniform":[], "paired_counts":[], **{f"fixed_{j}":[] for j in range(3)}}
    for key,(a,b,labels) in sorted(read_gap().items()):
        period = int(b.max())+1
        row = {name:examine(a,ends,labels,period) for name,ends in
               (("raw",b), ("clip",clipping(a,b,0)), ("clip_early",clipping(a,b,1)))}
        row["speakers"] = len(np.unique(labels))
        row["with_ties"] = {}
        ix = pairs(a,b,period)
        basic = uniform(a,b,len(np.unique(labels)),draws,np.random.default_rng([SEED,key,0]))
        paired,sizes = balanced(a,b,labels,draws,np.random.default_rng([SEED,key,1]))
        row["pair_log2_assignments"] = sizes
        for name in values:
            if name=="uniform":
                states = basic
            elif name=="paired_counts":
                states = paired
            else:
                j = int(name[-1])
                states,_ = balanced(a,b,labels,draws,np.random.default_rng([SEED,key,j+2]),j)
            trial = measures(ix,states)
            values[name].append(trial)
            row[name] = distribution(trial[:,3],row["raw"]["observed"][3])
            row["with_ties"][name] = distribution(trial[:,3]+trial[:,2],
                                                   sum(row["raw"]["observed"][2:]))
        stats[key] = row
    macro = {}
    for scenario in ("raw","clip","clip_early"):
        macro[scenario] = {key:np.mean([r[scenario][key] for r in stats.values()],axis=0).tolist()
                           for key in ("observed","exact","all_distinct_events")}
        print(scenario,macro[scenario]["observed"],macro[scenario]["exact"],flush=True)
    tests = {}
    for name,rows in values.items():
        avg = np.mean(rows,axis=0)
        tests[name] = {metric:distribution(avg[:,i],macro["raw"]["observed"][i])
                       for i,metric in enumerate(KEYS)}
        tests[name]["post_plus_tie_minus_pre"] = distribution(
            avg[:,3]+avg[:,2],sum(macro["raw"]["observed"][2:]))
        print(name, tests[name][KEYS[-1]],flush=True)
    strata = {}
    for k in (2,3,4):
        subset = [i for i,r in enumerate(stats.values()) if r["speakers"]==k]
        def average(field):
            return float(np.mean([r["raw"][field][3] for r in stats.values()
                                  if r["speakers"]==k]))
        obs = average("observed")
        strata[k] = dict(meetings=len(subset),observed=obs,exact=average("exact"),
                         simulated={name:distribution(np.mean([rows[i][:,3] for i in subset],axis=0),obs)
                                    for name,rows in values.items()})
    report = dict(source_sha256=SHA, seed=SEED, draws=draws, metrics=KEYS,
                  meetings=stats, macro=macro, simulations=tests, by_speakers=strata,
                  fixed_partitions={k:pairings(k) for k in (2,3,4)},
                  limits="Fixed annotation geometry, equal meeting weights, no inference "
                         "about intent. Conditional count preservation fixes pair membership. "
                         "Fixed partitions use sorted within-meeting speaker indices; "
                         "paired_counts mixes over legal pair choices. In dyads all "
                         "partitions coincide. Clipping is a counterfactual. "
                         "Circular period is largest reported end tick plus one.")
    DEST.parent.mkdir(exist_ok=True,parents=True)
    DEST.write_text(json.dumps(report,allow_nan=False,indent=2)+"\n",encoding="utf8")


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--draws",type=int,default=4999)
    run(p.parse_args().draws)
