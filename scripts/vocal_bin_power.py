"""Conditional sensitivity of the existing 8-bin transition rule.

Run python -B scripts/vocal_bin_power.py after vocal_acoustic_bins.py.
For each design all observed run lengths AND the exact label counts in
every run are fixed. The endpoint design also fixes each endpoint.
Simulations alter ordering only. A planted affinity multiplies the odds
of choosing the favored label(s) among the remaining copies by 20. If
unavailable it has no effect. This is conditional on sparse label support,
not a population power estimate or an empirical linguistic model.
"""
from itertools import permutations, product
import json
import math

import numpy as np

from vocal_bin_skeptic import (SOURCE, OUT, K, read_groups, observed, randomized,
                               counts, gains, scores, digest)

DEST = OUT/"bin_power.json"
SEED = 281727
BANK = 99999
TRIALS = 2048
WEIGHT = 20.
FAMILY = 216
DESIGNS = (("spec40","fixed_ends"), ("env4","within"))
CASES = {
    "no_order": ("uniform",)*3,
    "repeat_only": ("repeat",)*3,
    "switch_only": ("switch",)*3,
    "shared_cycle": ("next",)*3,
    "shared_backward": ("prior",)*3,
    "opposite_release": ("next","prior","prior"),
    "opposite_external": ("next","next","prior"),
}


def arrangement_count(runs, mode):
    values = [x if mode=="within" else x[1:-1] for x in runs]
    return math.prod(math.factorial(len(x))//math.prod(math.factorial(int(v))
                     for v in np.bincount(x)) for x in values)


def planted(segment, mode, rule, n, rng, k=K, weight=WEIGHT):
    if mode not in ("within","fixed_ends") or rule not in ("uniform","repeat","switch","next","prior"):
        raise ValueError("Unknown design or rule")
    if len(segment)<2 or min(segment)<0 or max(segment)>=k or n<1 or weight<=0:
        raise ValueError("Invalid simulation inputs")
    x = np.tile(segment,(n,1))
    edge = int(mode=="fixed_ends")
    stop = len(segment)-edge
    interior = segment[edge:stop]
    if len(np.unique(interior))<2:
        return x
    remaining = np.tile(np.bincount(interior,minlength=k),(n,1))
    idx = np.arange(n)
    for j in range(edge,stop):
        mass = remaining.astype(float)
        if j and rule!="uniform":
            last = x[:,j-1]
            dest = (last+{"repeat":0,"switch":0,"next":1,"prior":-1}[rule])%k
            mass[idx,dest] *= (1/weight if rule=="switch" else weight)
        cdf = np.cumsum(mass,axis=1)
        chosen = np.sum(rng.random(n)[:,None]*cdf[:,-1:] >= cdf,axis=1)
        x[:,j] = chosen
        remaining[idx,chosen] -= 1
    if np.any(remaining):
        raise ValueError("Failed to preserve composition")
    return x


def plant_tables(group, mode, rule, n, rng):
    return sum((counts(planted(x,mode,rule,n,rng)) for x in group),
               np.zeros((n,K,K), dtype=int))


def null_scores(groups, mode, rng, n=BANK):
    out = []
    for i in range(0,n,1000):
        size = min(1000,n-i)
        out.append(scores(*(randomized(s,mode,size,rng) for s in groups)))
    return np.concatenate(out)


def tails(x, bank):
    """Monte Carlo upper tail, including all ties, with a plus-one correction."""
    ordered = np.sort(bank)
    return (len(bank)+1-np.searchsorted(ordered,x-1e-10))/(len(bank)+1)


def summarize(x, bank):
    result = {}
    for j, target in enumerate(("T5_to_T9", "T9_to_T5", "both_to_field")):
        row = {}
        for i, label in enumerate(("unigram", "pooled_repeat")):
            values = x[:,j,i]
            p = tails(values,bank[:,j,i])
            row[label] = dict(median_bits=float(np.median(values)),
                              positive=int((values>1e-10).sum()),
                              raw05=int((p<=.05).sum()),
                              first_step=int((p<=.05/FAMILY).sum()),
                              positive_first_step=int(((values>1e-10)&(p<=.05/FAMILY)).sum()))
        row["positive_both"] = int(np.sum(np.min(x[:,j],axis=1)>1e-10))
        result[target] = row
    return result


def exact_external(groups):
    """Enumerate the small field test orbit with the trained model fixed."""
    a,b,c = groups
    if any(len(x)>8 for x in c) or arrangement_count(c,"within")>10000:
        raise ValueError("Use only the small target-only comparison")
    train = observed(a)+observed(b)
    tables = [observed([np.asarray(seq) for seq in batch])
              for batch in product(*(sorted(set(permutations(x))) for x in c))]
    z = gains(np.broadcast_to(train,(len(tables),K,K)),np.stack(tables))
    truth = gains(train,observed(c))
    return dict(arrangements=len(tables), observed_bits=truth.tolist(),
                rank=np.sum(z>=truth-1e-10,axis=0).tolist(),
                best_possible_rank=np.sum(z>=z.max(0)-1e-10,axis=0).tolist())


def run():
    data = json.loads(SOURCE.read_text())
    records = []
    for i, (method, mode) in enumerate(DESIGNS):
        groups = read_groups(data, method)
        null = null_scores(groups,mode,np.random.default_rng([SEED,i,0]))
        info = [dict(lengths=list(map(len,g)),
                     labels=np.bincount(np.concatenate(g),minlength=K).tolist(),
                     arrangements=arrangement_count(g,mode)) for g in groups]
        row = dict(method=method, mode=mode, occupancy=info, controls={})
        if method=="env4":
            row["exact_target_only"] = exact_external(groups)
        for j,(case,rules) in enumerate(CASES.items(),1):
            rng = np.random.default_rng([SEED,i,j])
            test = scores(*(plant_tables(g,mode,r,TRIALS,rng) for g,r in zip(groups,rules)))
            row["controls"][case] = summarize(test,null)
            print(method,case,[(r["unigram"]["raw05"],r["unigram"]["first_step"],
                                r["pooled_repeat"]["first_step"]) for r in
                               row["controls"][case].values()],flush=True)
        records.append(row)
    obj = dict(seed=SEED, draws=TRIALS, null_draws=BANK, family=FAMILY, odds=WEIGHT,
               source_hash=digest(SOURCE), designs=records,
               limits="Empirical run composition fixed, conditionally simulated order. "
                      "No independent speakers or recordings. One null bank per design "
                      "shared across simulations. First-step is .05/216, not an achieved "
                      "joint Holm discovery rate. Affinity cannot create absent labels.")
    DEST.write_text(json.dumps(obj, indent=2, allow_nan=False)+"\n", encoding="utf8")


if __name__=="__main__":
    run()
