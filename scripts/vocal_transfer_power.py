"""Disjoint transfer sensitivity with paired, time-reversed hard negatives.

Run python -B scripts/vocal_transfer_power.py with the optional CUDA backend.
Use --verify for an independent CPU distance replay on the first complete
paired trial. No recordings, monitoring data or listener input are used.

The signal fraction is a squared projection in normalized spectral-feature
space, never an acoustic signal-to-noise ratio. Detection means rank <=10
of 200 including identity. This descriptive threshold is not a p-value.
Rates refer only to the specified synthetic population, with independent
corpora and paired methods, trajectories, counts and strengths inside each.
"""
import argparse
import json
from math import sqrt
from time import perf_counter

import numpy as np

import vocal_phase_null as phase

DEST = phase.OUT/"transfer_power"
SEED = 95813641
SHAPES = ((16, 36), (52, 9))
FRACTIONS = (.02, .05, .10, .20, .40, .80)
COPIES = (1, 3, 6)
METRICS = ("best", "median_nearest", "mean_three", "third")
DRAWS = 199
TOP = 10
TRIALS = 200
# Source-specific time correlation, centered dispersion, shared and source tilt.
# Plausible stress ranges only. They do not reproduce the field distribution.
PARAMS = ((.52, .25, .50, .42), (.44, .29, .50, .42), (.35, .55, .36, .28))
SHARED = np.linspace(-1., 1., 24)
SHARED /= np.sqrt(np.mean(SHARED**2))
GRID = np.arange(40, dtype=float)
ENVELOPE = np.exp(-.5*((GRID-19.5)/6.)**2)[None, :, None]


def residual(x):
    y = x-x.mean(2, keepdims=True)
    return phase.normalize(y-y.mean(1, keepdims=True))


def source(rng, n, parameters):
    """Each source has one nuisance trajectory and independent event noise."""
    rho, dispersion, shared, specific = parameters
    z = rng.standard_normal((n, 40, 24))
    for i in range(1, 24):
        z[:, :, i] = .62*z[:, :, i-1] + sqrt(1-.62**2)*z[:, :, i]
    for i in range(1, 40):
        z[:, i] = rho*z[:, i-1] + sqrt(1-rho*rho)*z[:, i]
    tilt = rng.standard_normal(24)
    tilt -= tilt.mean()
    tilt /= np.sqrt(np.mean(tilt**2))
    x = (1+dispersion*ENVELOPE)*z + ENVELOPE*(shared*SHARED + specific*tilt)
    return residual(x)


def warp(rng, x):
    """Smooth endpoint-fixed warps inside the DTW radius. Linear sampling."""
    n = len(x)
    t = np.pi*GRID/39
    depth = rng.choice((-1., 1.), (n, 1))*rng.uniform(2., 3.25, (n, 1))
    bend = rng.uniform(-.75, .75, (n, 1))
    u = GRID+depth*np.sin(t)+bend*np.sin(2*t)
    u[:, (0, -1)] = (0., 39.)
    k = np.minimum(np.floor(u).astype(int), 38)
    alpha = (u-k)[:, :, None]
    i = np.arange(n)[:, None]
    y = x[i, k]*(1-alpha)+x[i, k+1]*alpha
    return residual(y), u


def orthogonal(noise, target):
    """Remove chance projection onto a unit-RMS target, then restore unit RMS."""
    projection = np.mean(noise*target, axis=(1, 2), keepdims=True)
    return phase.normalize(noise-projection*target)


def anchor_bank(a, slots, target):
    """Share every unmodified cost across levels and nested disjoint counts.

    Each forward mixture has exact cosine sqrt(f) with the warped target.
    Its matched hard negative reverses the entire mixed trajectory, preserving
    frame multiset, norms, temporal power spectrum and undirected local costs.
    """
    carrier = orthogonal(a[slots], target)
    bank = [a]
    use = [np.arange(len(a))]
    offset = len(a)
    for f in FRACTIONS:
        planted = sqrt(f)*target+sqrt(1-f)*carrier
        for x in (planted, planted[:, ::-1]):
            bank.append(x)
            for k in COPIES:
                ids = np.arange(len(a))
                ids[slots[:k]] = offset + np.arange(k)
                use.append(ids)
            offset += len(slots)
    return np.concatenate(bank), np.stack(use)


def cases():
    rows = [dict(direction="independent", fraction=0., copies=0)]
    return rows + [dict(direction=direction, fraction=f, copies=k)
                   for f in FRACTIONS for direction in ("forward", "reverse") for k in COPIES]


def scene(shape, i):
    """Paired corpus. Sample queries and anchors without replacement."""
    nq, na = shape
    rng = np.random.default_rng([SEED, nq, na, i])
    left = source(rng, 16, PARAMS[0])
    right = source(rng, 36, PARAMS[1])
    if shape == SHAPES[0]:
        q, a, groups = left, right, np.zeros(16, int)
    elif shape == SHAPES[1]:
        q, a, groups = np.vstack((left, right)), source(rng, 9, PARAMS[2]), np.repeat([0, 1], [16, 36])
    else:
        raise ValueError("Unknown transfer design")
    n = max(COPIES)
    chosen = rng.choice(nq, n, replace=False)
    slots = rng.choice(na, n, replace=False)
    target, _ = warp(rng, q[chosen])
    bank, use = anchor_bank(a, slots, target)
    return q, groups, bank, use


def diagnostics(trials):
    """Describe unplanted sources. No field access and no parameter fitting."""
    def moments(x):
        center = x[:, 16:24]
        flanks = x[:, np.r_[0:16, 24:40]]
        left, right = x[:, :-1], x[:, 1:]
        return [sqrt(np.mean(center**2)/np.mean(flanks**2)),
                np.mean(x.mean(0)**2),
                np.sum(left*right)/sqrt(np.sum(left**2)*np.sum(right**2))]

    result = []
    for shape in SHAPES:
        rows = []
        for i in range(trials):
            q, groups, bank, _ = scene(shape, i)
            rows.append([moments(q[groups == k]) for k in np.unique(groups)]
                        + [moments(bank[:shape[1]])])
        result.append(dict(shape=list(shape), median_by_source_anchors_last=np.median(rows, 0).tolist()))
    return dict(metrics=["center_flank_ratio", "mean_trajectory_energy", "adjacent_cosine"],
                trials=trials, results=result)


def statistics(d):
    """Smallest, median anchor minimum, mean first three and third greedy cost.

    Greedily delete both the winning query and anchor before choosing again.
    This is a fixed greedy rule, not an optimal assignment. The third cost
    requires three distinct matches. Each surrogate repeats the entire rule.
    """
    values = d.copy()
    n, nq, na = values.shape
    if min(nq, na) < 3:
        raise ValueError("Need three distinct rows and columns")
    rows = np.arange(n)
    median = np.median(values.min(1), axis=1)
    chosen = []
    for _ in range(3):
        i, j = np.divmod(values.reshape(n, -1).argmin(1), na)
        chosen.append(values[rows, i, j])
        values[rows, i, :] = np.inf
        values[rows, :, j] = np.inf
    return np.stack([chosen[0], median, np.mean(chosen, axis=0), chosen[-1]], axis=1)


def replay(q, bank, use, z, fixed, cpu=False):
    """One common draw across all scenarios. Only original anchors in the search."""
    outputs = []
    for batch in phase.rotations(q, z, fixed):
        if cpu:
            costs = np.stack([phase.reference(x, bank) for x in batch])
        else:
            costs = phase.costs(batch, bank)
        # Select the intended anchor set before optimizing each statistic.
        outputs.append(np.stack([statistics(costs[:, :, ids]) for ids in use], axis=1))
    s = np.concatenate(outputs)
    return (s <= s[0:1]+1e-10).sum(0)


def trial(i, cpu=False):
    result = []
    for shape in SHAPES:
        q, groups, bank, use = scene(shape, i)
        z = phase.factors([SEED, *shape, i, 1], DRAWS)
        result.append([replay(q, bank, use, z, fixed, cpu)
                       for fixed in (0., phase.template(q, groups))])
    return np.asarray(result).tolist()


def wilson(hits, n, z=1.95996398454):
    p = hits/n
    denominator = 1+z*z/n
    center = (p+z*z/(2*n))/denominator
    half = z*sqrt(p*(1-p)/n+z*z/(4*n*n))/denominator
    return [max(0., center-half), min(1., center+half)]


def rate(binary):
    hits, n = int(binary.sum()), len(binary)
    return dict(hits=hits, rate=hits/n, interval=wilson(hits, n))


def paired(fwd, rev):
    """Difference with conservative approximate joint interval on discordances.

    Subtract opposite endpoints of 97.5% Wilson intervals (Bonferroni split).
    No simultaneous coverage over the design grid is claimed.
    """
    positive, negative = int((fwd & ~rev).sum()), int((rev & ~fwd).sum())
    n = len(fwd)
    p, m = [wilson(x, n, 2.2414027276) for x in (positive, negative)]
    return dict(forward_only=positive, reverse_only=negative, difference=(positive-negative)/n,
                interval=[p[0]-m[1], p[1]-m[0]])


def summary(records):
    ranks = np.asarray(records)
    expected = (len(records), len(SHAPES), len(phase.METHODS), len(cases()), len(METRICS))
    if (not len(records) or ranks.dtype.kind not in "iu" or ranks.shape != expected or
            ranks.min() < 1 or ranks.max() > DRAWS+1):
        raise ValueError("Invalid rank table")
    hit = ranks <= TOP
    out = []
    for i, shape in enumerate(SHAPES):
        for j, method in enumerate(phase.METHODS):
            for m, metric in enumerate(METRICS):
                y = hit[:, i, j, :, m]
                grid = y[:, 1:].reshape(len(y), len(FRACTIONS), 2, len(COPIES))
                rows = []
                for k, count in enumerate(COPIES):
                    curve = []
                    first = None
                    for f, fraction in enumerate(FRACTIONS):
                        forward, reverse = grid[:, f, :, k].T
                        row = dict(fraction=fraction, forward=rate(forward), reverse=rate(reverse),
                                   paired=paired(forward, reverse))
                        if first is None and row["forward"]["rate"] >= .80:
                            first = dict(fraction=fraction, high_reverse=row["reverse"]["rate"] > .10)
                        curve.append(row)
                    rows.append(dict(copies=count, first_80=first, curve=curve))
                out.append(dict(shape=list(shape), method=method, metric=metric, n=len(y),
                                independent=rate(y[:, 0]), counts=rows))
    return out


def design(trials):
    multiplier = (1+DRAWS)*len(phase.METHODS)
    extra = len(FRACTIONS)*2*max(COPIES)
    return dict(version=1, seed=SEED, shapes=list(map(list, SHAPES)), params=list(map(list, PARAMS)),
                methods=list(phase.METHODS), metrics=list(METRICS), cases=cases(), trials=trials,
                rank_axes=["trial", "shape", "method", "case", "metric"],
                draws=DRAWS, top=TOP, gpu_paths_per_trial=multiplier*sum(nq*(na+extra) for nq, na in SHAPES),
                equivalent_paths_per_trial=multiplier*len(cases())*sum(nq*na for nq, na in SHAPES))


def run(trials=TRIALS, verify=False):
    if trials < 1:
        raise ValueError("Need at least one trial")
    DEST.mkdir(exist_ok=True, parents=True)
    metadata = design(trials)
    background = diagnostics(trials)
    path = DEST/f"power_{trials}.json"
    records = []
    elapsed = 0.
    if path.exists():
        old = json.loads(path.read_text())
        records = old["ranks"]
        elapsed = old["elapsed_s"]
        if (old["design"] != metadata or len(records) > trials or summary(records) != old["summary"]
                or old["background"] != background):
            raise ValueError("Stale or corrupt sensitivity table")
    if verify:
        if not records:
            raise ValueError("Run the GPU simulation before --verify")
        start = perf_counter()
        np.testing.assert_array_equal(trial(0, cpu=True), records[0])
        print("CPU matched all first-trial ranks", metadata["gpu_paths_per_trial"], "paths in",
              round(perf_counter()-start, 2), "s")
        return
    for i in range(len(records), trials):
        start = perf_counter()
        records.append(trial(i))
        elapsed += perf_counter()-start
        if i == 0 or len(records) % 5 == 0 or len(records) == trials:
            obj = dict(design=metadata, background=background, ranks=records, elapsed_s=elapsed,
                       summary=summary(records))
            temp = path.with_suffix(".tmp")
            temp.write_text(json.dumps(obj, allow_nan=False)+"\n", encoding="utf-8")
            temp.replace(path)
            print(len(records), "paired trials", round(elapsed, 2), "s, projected total",
                  round(elapsed*trials/len(records), 2), "s", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=TRIALS)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    run(args.trials, args.verify)
