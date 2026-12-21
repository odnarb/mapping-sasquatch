"""Calibrate 576 block-order ranks on independent synthetic log spectra.

Run python -B scripts/vocal_order_bias.py on the optional CUDA backend.
A full run takes many minutes. One GPU process, six resumable result files,
no recordings or listener input. Use --trials 2 for a small smoke check.

Each order re-runs the entire search. Rank one means the actual order has
the smallest cost. A rank is descriptive: smooth features are not generally
exchangeable under these 80 ms block permutations. Matching a shared nuisance
profile also need not mean matching a sequence of units.
"""
import argparse
from itertools import permutations
import json

import numpy as np

from vocal_cuda_dtw import available, permutation_scores
from vocal_scan import OUT

DEST = OUT / "order_bias"
SHAPES = ((139, 10), (52, 87))
RHOS = (0., .90, .98)
SCENARIOS = ("stationary", "tilt", "dispersion")
SEED = 61198417  # Separate from pilot runs.
N_ORDERS = 576
TOP = 28  # floor(576 * .05)
METRICS = ("best", "median_nearest")
METHODS = ("frame_centered", "time_residual")


def orders():
    """Fix center blocks 4,5 and reorder the four blocks on each side."""
    blocks = np.arange(40, dtype=np.int32).reshape(10, 4)
    return np.stack([blocks[list(left) + [4, 5] + list(right)].ravel()
                     for left in permutations(range(4))
                     for right in permutations(range(6, 10))])


def spectra(noise, rho, scenario):
    """Stationary Gaussian AR(1) before channel centering and any envelope.

    Bands are synthetic coordinates. Each event has its own innovation series.
    The two non-stationary profiles model shared center selection. Neither
    is a fitted distribution for any actual recording.
    """
    x = np.array(noise, dtype=np.float64, copy=True)
    if x.ndim != 3 or x.shape[1:] != (40, 24) or not 0 <= rho < 1:
        raise ValueError("Expected [events,40,24] noise and 0 <= rho < 1")
    scale = np.sqrt(1-rho*rho)
    for i in range(1, 40):
        x[:, i] = rho*x[:, i-1] + scale*x[:, i]
    x -= x.mean(axis=2, keepdims=True)
    g = np.exp(-.5*((np.arange(40)[None, :, None]-19.5)/6.)**2)
    if scenario == "tilt":
        x += 2*g*np.linspace(-1., 1., 24)[None, None, :]
    elif scenario == "dispersion":
        x *= .20 + .80*g
    elif scenario != "stationary":
        raise ValueError("Unknown synthetic envelope")
    return x


def rank_search(costs):
    """Smaller is better. Count ties against the original, including itself."""
    nearest = costs.min(axis=1)  # best query for each anchor, per order
    stats = (nearest.min(axis=1), np.median(nearest, axis=1))
    return [int((s <= s[0] + 1e-10).sum()) for s in stats]


def replicate(shape, index, scenario, permutations_):
    """Paired noise draws across methods, smoothness levels and scenarios."""
    nq, na = shape
    rng = np.random.default_rng([SEED, nq, na, index])
    noise = rng.standard_normal((nq+na, 40, 24))
    rows = []
    for rho in RHOS:
        x = spectra(noise, rho, scenario)
        results = []
        for inputs in (x, x - x.mean(axis=1, keepdims=True)):
            d = permutation_scores(inputs[:nq], inputs[nq:], permutations_)
            results.append(rank_search(d))
            del d
        rows.append(results)
    return rows


def summary(records):
    """Report best and typical ranks, plus within-replicate paired changes."""
    ranks = np.asarray(records)
    n = len(ranks)
    if (not n or ranks.shape != (n, len(RHOS), len(METHODS), len(METRICS))
            or ranks.dtype.kind not in "iu" or ranks.min() < 1 or ranks.max() > N_ORDERS):
        raise ValueError("Invalid rank table")
    table = []
    for i, rho in enumerate(RHOS):
        for j, metric in enumerate(METRICS):
            r = ranks[:, i, :, j]
            row = dict(rho=rho, metric=metric, trials=n)
            for k, method in enumerate(METHODS):
                x = r[:, k]
                row[method] = dict(first=int((x == 1).sum()), top28=int((x <= TOP).sum()),
                                   median_rank=float(np.median(x)))
            row["both_top28"] = int((r.max(axis=1) <= TOP).sum())
            row["median_paired_rank_delta"] = float(np.median(r[:, 1]-r[:, 0]))
            table.append(row)
    return table


def run_group(dest, shape, scenario, trials):
    """Checkpoint every ten replicates. Resume only the same design."""
    dest.mkdir(parents=True, exist_ok=True)
    name = f"{scenario}_{shape[0]}x{shape[1]}_{trials}.json"
    path = dest / name
    design = dict(version=1, seed=SEED, scenario=scenario, shape=list(shape), trials=trials,
                  orders=N_ORDERS, permuted="query", rhos=list(RHOS),
                  methods=list(METHODS), metrics=list(METRICS), top_rank=TOP,
                  rank_axes=["trial", "rho", "method", "metric"])
    records = []
    if path.exists():
        previous = json.loads(path.read_text(encoding="utf-8"))
        records = previous["ranks"]
        if previous["design"] != design or len(records) > trials or summary(records) != previous["summary"]:
            raise ValueError("Existing file is inconsistent. Keep it separate from the new run.")
    idx = orders()
    for i in range(len(records), trials):
        records.append(replicate(shape, i, scenario, idx))
        if len(records) % 10 == 0 or len(records) == trials:
            payload = dict(design=design, ranks=records, summary=summary(records))
            temp = path.with_suffix(".tmp")
            temp.write_text(json.dumps(payload, allow_nan=False)+"\n", encoding="utf-8")
            temp.replace(path)
    print(name, "best, top-28 counts (frame-centered, residual) by rho",
          [(r["rho"], *(r[k]["top28"] for k in METHODS))
           for r in summary(records) if r["metric"] == "best"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=240)
    parser.add_argument("--scenario", choices=SCENARIOS, action="append")
    args = parser.parse_args()
    if args.trials < 1:
        parser.error("Need at least one replicate")
    if not available():
        parser.error("Optional CUDA backend unavailable")
    for scenario in args.scenario or SCENARIOS:
        for shape in SHAPES:
            run_group(DEST, shape, scenario, args.trials)
