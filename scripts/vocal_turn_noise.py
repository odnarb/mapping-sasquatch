"""Sensitivity of labelled end-to-start timing to missing and imperfect event labels.

Uses a local timing extract, not audio. Conditional resampling describes only
measurement error on these fixed meetings. Each event moves intact. No fitting
of errors to field data, no inference of causal responses or speaker identity.
"""
import argparse
import json
from pathlib import Path

import numpy as np
from vocal_scan import OUT
from vocal_turn_controls import WIDTH, DEFAULT, read

METRICS = ("post", "pre", "tied", "post_minus_pre", "post_minus_phase", "pre_minus_phase")
# name, probability of replacing voice by a different voice, missed-event
# probability, maximum uniform signed timestamp jitter in 100 ms units
CONDITIONS = [("clean", 0, 0, 0), ("jitter100", 0, 0, 1), ("jitter300", 0, 0, 3),
              ("jitter500", 0, 0, 5), ("jitter1000", 0, 0, 10),
              ("swap10", .1, 0, 0), ("swap30", .3, 0, 0),
              ("random_labels", None, 0, 0), ("loss25", 0, .25, 0),
              ("loss50", 0, .50, 0), ("mild", .10, .25, 1), ("heavy", .30, .50, 5)]


def prepare(events, jitter):
    """Keep every possible pair for the largest requested perturbation."""
    start, end, lab = zip(*events)
    n = max(end) + 1
    r = WIDTH + 2*jitter
    if n <= 2*r or len(set(lab)) < 2:
        raise ValueError("Record too short or only one voice")
    lag = np.subtract.outer(start, end)
    lag = (lag + n//2) % n - n//2
    # Events cannot have two speaker labels. Self-pairs always contribute zero.
    i, j = np.where((np.abs(lag) <= r) & ~np.eye(len(events), dtype=bool))
    _, speaker = np.unique(lab, return_inverse=True)
    return n, speaker, i, j, lag[i, j]


def sample(spec, swap, miss, jitter, trials, rng):
    n, labels, i, j, lag = spec
    shape = (trials, len(labels))
    k = int(max(labels)) + 1
    if swap is None:
        code = rng.integers(0, k, shape)
    elif swap:
        code = (labels + (rng.random(shape) < swap)*rng.integers(1, k, shape)) % k
    else:
        code = np.broadcast_to(labels, shape)
    if miss:
        code = np.where(rng.random(shape) < miss, -1, code)
    count = (code >= 0).sum(axis=1)
    if np.any(count == 0):
        raise ValueError("Resampling removed all events")
    pairs = count**2 - sum((code == v).sum(axis=1)**2 for v in range(k))
    eligible = (code[:, i] != code[:, j]) & (code[:, i] >= 0) & (code[:, j] >= 0)
    if jitter:
        delta = rng.integers(-jitter, jitter+1, shape)
        gap = lag + delta[:, i] - delta[:, j]
    else:
        gap = lag
    post = (eligible & (gap >= 1) & (gap <= WIDTH)).sum(axis=1)/count
    pre = (eligible & (gap <= -1) & (gap >= -WIDTH)).sum(axis=1)/count
    tied = (eligible & (gap == 0)).sum(axis=1)/count
    phase = WIDTH * pairs / (count*n)
    return np.column_stack((post, pre, tied, post-pre, post-phase, pre-phase))


def simulate(groups, trials, seed, chunk=128, conditions=CONDITIONS):
    if trials < 1 or chunk < 1 or not groups:
        raise ValueError("Trials, chunk and number of meetings must be positive")
    out = {"seed": seed, "meetings": len(groups), "trials": trials, "batch": chunk,
           "metrics": METRICS, "conditions": {},
           "units": "Other-voice pairs per retained interval, then equal meeting means. No claim of independent trials or responses."}
    for ix, (name, swap, miss, jitter) in enumerate(conditions):
        num = trials if ix or swap or miss or jitter or swap is None else 1
        result = np.zeros((num, len(METRICS)))
        for key in sorted(groups):
            spec = prepare(groups[key], jitter)
            rng = np.random.default_rng([seed, ix, key])
            for start in range(0, num, chunk):
                dest = result[start:start+chunk]
                dest += sample(spec, swap, miss, jitter, len(dest), rng)
        result /= len(groups)
        out["conditions"][name] = dict(
            swap=swap, loss=miss, jitter_ticks=jitter, n=num, mean=result.mean(axis=0).tolist(),
            central95=np.quantile(result, [.025, .975], axis=0).tolist(),
            positive=(result > 1e-12).sum(axis=0).tolist())
        print(name, np.round(result.mean(axis=0), 5), flush=True)
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--csv", type=Path, default=DEFAULT)
    p.add_argument("--seed", type=int, default=551937)
    p.add_argument("--trials", type=int, default=4096)
    p.add_argument("--output", type=Path, default=OUT / "timing" / "turn_noise.json")
    args = p.parse_args()
    data, info = read(args.csv)
    report = simulate(data, args.trials, args.seed)
    report["input_check"] = info
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2)+"\n", encoding="utf8")
