"""Finite-corpus sensitivity on short annotated Naija passages.

Run python -B scripts/vocal_naija_sparse.py. Requires the same private
filtered input and unchanged prediction code as vocal_naija.py. All
recording triples reuse a fixed set of eleven monologues. Never treat
the resulting trial count as an independent speaker sample size.
"""
import argparse
from collections import Counter
from itertools import combinations
import json
from math import factorial, prod

import numpy as np

import vocal_naija as n

DEST = n.DEST.with_name("naija_sparse.json")
SEED = 814931
REPEATS = 24
DRAWS = 199
SIZES = (7, 38, 62, 103, 203)
METHODS = ("refit_all", "hold_training_fixed")
FAMILY = 216  # Earlier acoustic screen. Only used for the orbit-size diagnostic.
THRESHOLD = .025


def triples(recs, train):
    """Every unordered training pair against every opposite-topic monologue."""
    if train not in n.DOMAINS or len({r.speaker for r in recs}) != len(recs):
        raise ValueError("Need a known topic and disjoint speaker labels")
    for a, b in combinations([r for r in recs if r.domain == train], 2):
        for c in recs:
            if c.domain != train:
                yield a, b, c


def window(runs, target, rng):
    """Random feasible starting run, nearest whole-run prefix. No wraparound."""
    edges = np.array([len(run)-1 for run in runs])
    if target<1 or target>edges.sum() or np.any(edges<1):
        raise ValueError("Insufficient transitions or invalid run")
    starts = np.count_nonzero(edges[::-1].cumsum() >= target)
    begin = int(rng.integers(starts))
    count = int(np.argmin(np.abs(edges[begin:].cumsum()-target))) + 1
    return runs[begin:begin+count]


def orbit(runs, feature):
    """Count distinct held-out label orders including the observed one.

    Permutations preserve counts, endpoints and run boundaries. Duplicate
    transition tables or prediction ties can shrink the attainable evidence.
    """
    return prod(factorial(len(x)-2)//prod(factorial(k) for k in
                Counter(x[1:-1, feature]).values()) for x in runs)


def permutations(lengths, size, rng):
    """Map columns to themselves at all endpoints. Interior draws are uniform."""
    end = np.cumsum(lengths)
    positions = np.arange(end[-1])
    movable = np.ones(len(positions), bool)
    movable[end-1] = False
    movable[end-lengths] = False
    positions = positions[movable]
    origin = np.repeat(np.arange(len(lengths)), lengths)[movable]
    keys = origin[None, :] + rng.random((size, len(positions)))
    rows = np.tile(np.arange(end[-1]), (size+1, 1))
    rows[1:, positions] = positions[np.argsort(keys, axis=1)]
    return rows


def histograms(runs, draws, rng):
    """Observed table, one matched null trial, then the shared null bank."""
    lengths = np.array(list(map(len, runs)))
    ix = permutations(lengths, draws+1, rng)
    left = np.ones(ix.shape[1], bool)
    left[lengths.cumsum()-1] = False
    cols = np.flatnonzero(left)
    values = np.concatenate(runs)
    labels = values[ix]
    codes = 8*labels[:, cols]+labels[:, cols+1]
    offsets = (np.arange(len(ix))[:, None, None]*2+np.arange(2))*64
    return np.bincount((codes+offsets).ravel(), minlength=len(ix)*128).reshape(-1, 2, 8, 8)


def evaluate(train, test, fixed):
    """Two samples by two features. Compare both to the same randomized bank."""
    if fixed:
        train = np.broadcast_to(train[0], train.shape)
    scores = n.order.gains(train, test)[..., 1]  # existing pooled-repeat comparator
    obs = scores[:2]
    extreme = (scores[2:, None, :] >= obs-1e-10).sum(0)
    return obs, (extreme+1)/(len(scores)-1)


def summarize(values):
    """All fractions describe this sample design and its fixed recording pool."""
    counts, enough, gains, pvals = [np.asarray(x) for x in zip(*values)]
    report = {
        "samples": len(values),
        "transitions_p10_p50_p90": np.percentile(counts, [10, 50, 90], axis=0).tolist(),
    }
    for j, feature in enumerate(n.FEATURES):
        record = {"test_orbit_size_one": int((enough[:, j] == 1).sum()),
                  "test_orbit_below_4320": int((enough[:, j]<FAMILY/.05).sum())}
        for k, method in enumerate(METHODS):
            result = {}
            for q, sample in enumerate(("observed", "matched_null")):
                gain, tail = gains[:, k, q, j], pvals[:, k, q, j]
                positive = gain>1e-10
                passed = positive & (tail <= THRESHOLD)
                result[sample] = {
                    "median_bits": float(np.median(gain)),
                    "positive": int(positive.sum()),
                    "positive025": int(passed.sum()),
                    "positive025_test_immovable": int((passed & (enough[:, j]==1)).sum()),
                }
            record[method] = result
        report[feature] = record
    return report


def panel(recs, train, target, repeats=REPEATS, draws=DRAWS, seed=SEED):
    if repeats < 1 or draws < 1:
        raise ValueError("Need positive repeats and draws")
    groups = list(triples(recs, train))
    if not groups:
        raise ValueError("Need two training and at least one test recording")
    values, deletion = [], []
    for i, group in enumerate(groups):
        # Separate sample and permutation streams. Increasing the null bank
        # never shifts recording windows or any other recording triple.
        init = [seed, n.DOMAINS.index(train), target, i]
        sr, rg = [np.random.default_rng([*init, j]) for j in range(2)]
        for _ in range(repeats):
            a, b, c = [window(r.runs, target, sr) for r in group]
            counts = [sum(len(run)-1 for run in x) for x in (a, b, c)]
            # Cap after counting, solely for summaries relative to 4320.
            enough = [min(4320, orbit(c, k)) for k in range(2)]
            x = histograms(a+b, draws, rg)
            y = histograms(c, draws, rg)
            gains, tails = zip(*(evaluate(x, y, fixed) for fixed in (False, True)))
            entry = counts, enough, gains, tails
            values.append(entry)
            if all(r.name != n.OMIT for r in group):
                deletion.append(entry)
    return {"train": train, "target_per_recording": target, "triples": len(groups),
            "all": summarize(values),
            "without_alignment_outlier": summarize(deletion) if deletion else None}


def run(repeats=REPEATS, draws=DRAWS):
    recs = n.load(n.SOURCE)
    report = {
        "sha256_lf": n.SHA, "seed": SEED, "repeats_per_triple": repeats,
        "draws": draws, "recordings": len(recs), "omit": n.OMIT, "designs": [],
        "interpretation": [
            "Descriptive finite-corpus checks on SUD_Naija-NSC tags and word duration bands.",
            "All training pairs and opposite-topic test files reuse eleven recordings.",
            "Each window is a contiguous block of retained runs, with no transitions between runs.",
            "Transition count columns are training A, training B and held-out C in that order.",
            "Every randomized run preserves counts and endpoints. Both features share permutations.",
            "Refit_all changes order in training and testing. Hold_training_fixed randomizes only C.",
            "Matched_null uses a separate randomized trial from the same conditional distribution.",
            "Positive025 means positive repeat-baseline gain and upper-tail rank <= .025.",
            "These are recovery rates, not significance tests across sample sizes or methods.",
            "4320 possible orders are necessary but insufficient to reach .05/216 with a held-out",
            "exact test. The surrogate bank is too small to assess that acoustic-screen threshold.",
            "No predictions from audio. Word boundaries and category tags are already supplied.",
        ],
    }
    for size in SIZES:
        for train in n.DOMAINS:
            row = panel(recs, train, size, repeats, draws)
            report["designs"].append(row)
            tab = row["all"]
            print(size, train, tab["samples"], "insufficient orbit", tab[n.FEATURES[0]]["test_orbit_below_4320"],
                  "positive025", [[tab[f][m][s]["positive025"] for m in METHODS
                                   for s in ("observed","matched_null")] for f in n.FEATURES], flush=True)
    DEST.parent.mkdir(parents=True, exist_ok=True)
    DEST.write_text(json.dumps(report, indent=2, allow_nan=False)+"\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=REPEATS)
    parser.add_argument("--draws", type=int, default=DRAWS)
    args = parser.parse_args()
    run(args.repeats, args.draws)
