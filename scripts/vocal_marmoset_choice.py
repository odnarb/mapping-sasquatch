"""Sensitivity to unequal destination availability and initial-label bias.

Run python -B scripts/vocal_marmoset_choice.py from the repository root.
Uses the same inputs and finite-corpus samples as vocal_marmoset_power.py.
All outputs are descriptive follow-ups to that experiment.

For a switch from label i, label i is unavailable. Raw switched-to counts
can poorly estimate destination weights. Fit a conditional-choice model
with a common destination weight vector, removing i from each choice set.
Compare uniform run shuffles to draws weighted by a known repeat-only
chain. The chain is the frozen synthetic control from the power study.
Its use with observed data is a sensitivity check, not a prespecified law.
"""
import argparse
from hashlib import sha256
from itertools import product
import json
import math

import numpy as np

import vocal_marmoset as m
import vocal_marmoset_power as p

DEST = m.DEST.with_name("marmoset_choice.json")
METRICS = ("pooled_counts", "choice_fit")
TESTS = ("uniform", "chain_weighted")
CASES = ("observed", "repeat_only")
SIZES = p.DESIGNS
OFF = 1 - np.eye(m.K)
EPS = 1e-10


def estimate(switches, iterations=5000):
    """Minorization-maximization for Luce choice with one pseudo choice set.

    For observed row totals s and arrival counts d, maximize over normalized w:
        sum_j (d_j + .5) log w_j - sum_i s_i log(1-w_i).
    The prior adds .5 choices per label from an unrestricted choice set.
    The linear minorizer of each negative log denominator gives the update
    below. Stop on the log-weight score equations, independent of sample size.
    """
    arrivals = switches.sum(-2) + .5
    departures = switches.sum(-1)
    w = arrivals/arrivals.sum(-1, keepdims=True)
    for _ in range(iterations):
        exposure = departures/(1-w)
        total = .5*m.K + exposure.sum(-1, keepdims=True) - exposure
        error = np.max(np.abs(1 - w*total/arrivals))
        if error < 1e-8:
            return w
        w = arrivals/total
        w /= w.sum(-1, keepdims=True)
    raise ArithmeticError("Conditional-choice fit failed to converge")


def log_ratios(switches, weights):
    """Log ratio for switches. The probability of a self-edge cancels."""
    base = weights[..., None, :] * OFF
    base /= base.sum(-1, keepdims=True)
    full = (switches + 4*base) / (switches.sum(-1, keepdims=True)+4)
    return np.log2((full+np.eye(m.K))/(base+np.eye(m.K)))


def scores(design, train, test, fixed=None):
    """Both models share the same held-out folds and within-recording weights."""
    shape = (*train.shape[:-1], m.K, m.K)
    switches = (design.disjoint @ train).reshape(shape)*OFF
    target = test.reshape(shape)
    counts = switches.sum(-2) + .5
    choice = estimate(switches) if fixed is None else fixed
    return np.stack([(target*log_ratios(switches, w)).sum((-1,-2)).mean(-1)
                     for w in (counts, choice)], axis=-1)


def substituted(design, changing, options, fixed=None):
    delta = options - design.raw[changing].astype(np.int16)
    fold = design.fold[:, changing].astype(float)
    train = design.train + fold @ delta
    test = design.test + (fold*design.weights[changing]) @ delta
    return scores(design, train, test, fixed)


def exact_endpoints(corpus, max_combinations=200000):
    """Enumerate every distinct fixed-endpoint table, restoring multiplicities."""
    law = p.Alternatives(corpus, "runs_and_ends")
    d = p.Design(corpus, np.arange(len(corpus.rows)))
    observed = scores(d, d.train, d.test)
    # Per-bout symbol counts and endpoints fix all off-diagonal row/column
    # sums when self counts are fixed. Both baselines are then constant.
    fixed = estimate((d.disjoint @ d.train).reshape(-1, m.K, m.K)*OFF)
    choices, multiplicities = [], []
    for i in np.flatnonzero(law.movable):
        offset = law.offsets[i]
        options = law.options[offset:offset+law.sizes[i]]
        tables, counts = np.unique(options, axis=0, return_counts=True)
        choices.append(tables)
        multiplicities.append(counts)
    n = math.prod(len(x) for x in choices)
    total = math.prod(int(x.sum()) for x in multiplicities)
    if n > max_combinations or total > np.iinfo(np.int64).max:
        raise ValueError("Endpoint orbit exceeds enumeration budget")
    if not choices:
        results = observed[None, :]
        weights = np.ones(1, dtype=int)
    else:
        ix = np.array(list(product(*(range(len(x)) for x in choices))))
        weights = np.prod([counts[ix[:, j]] for j, counts in enumerate(multiplicities)], axis=0)
        blocks = []
        for at in range(0, n, 512):
            batch = ix[at:at+512]
            options = np.stack([tables[batch[:, j]] for j, tables in enumerate(choices)], axis=1)
            blocks.append(substituted(d, law.movable, options, fixed))
        results = np.concatenate(blocks)
    if weights.sum() != total:
        raise ArithmeticError("Lost orbit weight")
    report = {"files": len(choices), "configurations": n, "run_orders": total}
    for j, key in enumerate(METRICS):
        extreme = int(weights[results[:, j] >= observed[j]-EPS].sum())
        rank = np.argsort(results[:, j])
        center = np.searchsorted(np.cumsum(weights[rank]), (total+1)//2)
        median = results[rank[center], j]
        report[key] = {"gain": float(observed[j]), "extreme": extreme,
                       "tail": extreme/total, "null_lower_median": float(median),
                       "excess": float(observed[j]-median)}
    return report


def paired_banks(law, ix, rng, weighted_rng, draws):
    """Use the original observed and synthetic samples, change only the test."""
    indices, exact = law.indices(ix, rng, draws)
    # Row zero of the original panel was a uniform synthetic control.
    # Here we only need the repeat-only draw (row one) and both null banks.
    if exact:
        density = np.ones(len(indices)-2)
        for j, i in enumerate(ix):
            w = np.diff(np.r_[0., law.cdfs[i], 1.])
            density *= w[indices[2:, j]-law.offsets[i]]
        if not np.isclose(density.sum(), 1.):
            raise ArithmeticError("Conditional mass does not sum to one")
        return indices[1:], density
    weighted = np.stack([np.searchsorted(law.cdfs[i], weighted_rng.random(draws))
                         + law.offsets[i] for i in ix], axis=-1)
    return np.vstack((indices[1:], weighted)), None


def trial(d, law, rng, weighted_rng, draws):
    """Axes of p: randomization law, observed or repeat-only, prediction model."""
    changing = law.movable[d.ix]
    ix = d.ix[changing]
    actual = scores(d, d.train, d.test)
    if not len(ix):
        return np.stack((actual, actual)), np.ones((2, 2, 2))
    indices, density = paired_banks(law, ix, rng, weighted_rng, draws)
    values = substituted(d, changing, law.options[indices])
    sample = np.stack((actual, values[0]))
    extreme = values[1:, None, :] >= sample-EPS
    if density is not None:
        tails = np.stack((extreme.mean(0), (extreme*density[:, None, None]).sum(0)))
    else:
        tails = (1 + extreme.reshape(2, draws, 2, 2).sum(1))/(draws+1)
    return sample, tails


def experiment(c, law, pairs, target, trials=p.TRIALS, draws=p.DRAWS):
    if trials < 1 or draws < 1:
        raise ValueError("Need positive sample and surrogate counts")
    sr, rg, wrg = [np.random.default_rng([p.SEED, pairs, target, j]) for j in (0, 1, 3)]
    rows = []
    for _ in range(trials):
        d = p.Design(c, c.sample(pairs, target, sr))
        rows.append(trial(d, law, rg, wrg, draws))
    gains, tails = (np.array(x) for x in zip(*rows))
    out = {"dyads": pairs, "target": target}
    for i, case in enumerate(CASES):
        out[case] = {}
        for j, metric in enumerate(METRICS):
            positive = gains[:, i, j] > EPS
            summary = {"gain_quantiles": p.summary(gains[:, i, j]),
                       "positive": int(positive.sum())}
            for k, label in enumerate(TESTS):
                passed = tails[:, k, i, j] <= .025
                summary[label] = {"tail025": int(passed.sum()),
                                  "positive025": int((passed & positive).sum())}
            out[case][metric] = summary
    return out


def run(trials=p.TRIALS, draws=p.DRAWS):
    if sha256(m.SOURCE.read_bytes()).hexdigest() != m.SHA:
        raise ValueError("Unexpected input version")
    c = p.Corpus(m.load(m.SOURCE))
    law = p.Alternatives(c, "runs")
    report = {
        "sha256": m.SHA, "seed": p.SEED, "trials": trials, "draws": draws,
        "interpretation": [
            "Post hoc sensitivity. Same six animals, within-bout and held-out dyad design as power.",
            "Exact endpoints uses all unique filenames. Tail is unadjusted and includes ties.",
            "The sample sizes are paired diagnostics at the previous nominal 0.025 threshold.",
            "Each row compares raw selection counts to a model correcting unequal destination exposure.",
            "Both null banks preserve token counts and self-edges. Weighted draws follow the exact",
            "conditional law of the frozen repeat-only generator with empirical initial-label bias.",
            "That generator was calibrated on this corpus. It is an oracle for its own synthetic",
            "draws and only a proxy for the natural data. No testing of field material or semantics.",
        ],
        "exact_endpoints": exact_endpoints(c), "designs": [],
    }
    print(report["exact_endpoints"], flush=True)
    for pairs, target in SIZES:
        row = experiment(c, law, pairs, target, trials, draws)
        report["designs"].append(row)
        print(pairs, target, [[row[case][model][test]["positive025"]
                              for model in METRICS for test in TESTS] for case in CASES], flush=True)
    DEST.parent.mkdir(parents=True, exist_ok=True)
    DEST.write_text(json.dumps(report, indent=2, allow_nan=False)+"\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=p.TRIALS)
    parser.add_argument("--draws", type=int, default=p.DRAWS)
    args = parser.parse_args()
    run(args.trials, args.draws)
