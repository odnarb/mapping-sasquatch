"""Balanced counterexamples to pitch-only identity following.

Run python -B scripts/vocal_identity_challenge.py --workers 3. Uses synthetic
signals only. Each seed gives a pair of mixtures with identical pre-contact
sources and noise. At contact the trajectories continue through each other
or turn back. Both have zero pitch velocity at contact. The order of F0s
after contact is therefore insufficient to identify their source.

Use the same untuned flank estimator and scoring gates as crossing_controls.
The contact time is supplied. This is deliberately favorable and cannot
establish caller identity in real recordings.
"""
import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import hashlib
import os
from pathlib import Path
import time

if __name__ == "__main__":
    for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[name] = "1"

import numpy as np

import vocal_crossing_controls as cc

va = cc.va
SEEDS = range(116100, 116612)
MODES = ("identical", "stable", "independent", "exchanged")
METHODS = ("rank", "slope", "timbre")
H = np.arange(1., 11.)


def phase(f):
    midpoint = .5*(f[1:]+f[:-1])
    p = np.r_[0., np.cumsum(midpoint)]*(2*np.pi/va.SR)
    return p-p[va.N//2]


def draw_weights(rng):
    weights = H**(-rng.uniform(.70, 1.05))*rng.uniform(.60, 1.40, len(H))
    return np.sqrt(2)*weights/np.linalg.norm(weights)


def scenarios(seed, duration):
    rng = np.random.default_rng(seed)
    base = rng.uniform(145, 315)
    spans = rng.uniform(480, 620, 2)
    t = np.clip(cc.T/duration, -.5, .5)
    # Phase and frequency meet continuously. The displacement vanishes
    # cubically at contact, keeping even a turning branch smooth there.
    shape = t*(1-np.exp(-(t/.08)**2))
    up = base*2**(spans[0]*shape/1200)
    down = base*2**(-spans[1]*shape/1200)
    curves = np.stack((up, down))
    phi = np.stack((phase(up), phase(down)))
    offsets = rng.uniform(0, 2*np.pi, (2, len(H)))
    w = np.stack([draw_weights(rng) for _ in range(4)])
    noise = va.unit(rng.normal(size=va.N))*10**(-24/20)
    envelope = np.sin(np.pi/2*np.clip((duration/2-abs(cc.T))/.015, 0, 1))**2
    fade = .5+.5*np.sin(np.pi/2*np.clip(cc.T/(.08*duration), -1, 1))
    # Use the same bases across conditions. Keep phase offsets with the
    # source even where its harmonic amplitude pattern changes.
    voiced = np.sin(phi[None, :, :, None]*H+offsets[:, None, None, :])
    for mode in MODES:
        idx = {"identical": (0, 0), "stable": (0, 1),
               "independent": (2, 3), "exchanged": (1, 0)}[mode]
        sounds = []
        for person in range(2):
            owner = 0 if mode == "identical" else person
            waves = voiced[owner]
            pre = waves @ w[owner]
            post = waves @ w[idx[person]]
            sounds.append(envelope*((1-fade)*pre+fade*post))
        a, b = sounds
        through = a[0]+b[1]+noise
        returning = np.where(cc.T < 0, through, a[1]+b[0]+noise)
        ref = curves[:, cc.CENTER].T
        alternate = np.where(cc.T[cc.CENTER, None] < 0, ref, ref[:, ::-1])
        yield mode, through, returning, ref, alternate


def trial(job):
    seed, duration = job
    rows = {}
    for mode, y, z, actual, alternate in scenarios(seed, duration):
        same = bool(np.array_equal(y, z))
        if same != (mode == "identical"):
            raise ValueError("Unexpected equality across identity labels")
        first = cc.evaluate(y, actual, duration)
        second = cc.evaluate(z, alternate, duration)
        if first["swap_required"] != first["scored"] or second["swap_required"]:
            raise ValueError("Unexpected flank ordering")
        rows[mode] = dict(through=first, returning=second, identical_samples=same)
    return seed, duration, rows


def summarize(records, rng):
    out = {}
    for mode in MODES:
        pairs = [r[mode] for r in records]
        common = [p for p in pairs if p["through"]["scored"] and p["returning"]["scored"]]
        result = dict(pairs=len(pairs), common_scored=len(common),
                      same_sum=sum(p["identical_samples"] for p in pairs))
        for name in ("through", "returning"):
            result[name] = {key: sum(p[name][key] for p in pairs) for key in pairs[0][name]}
        if common:
            ids = rng.integers(len(common), size=(cc.ITERATIONS, len(common)))
            for method in METHODS:
                a, b = [np.array([p[name][method+"_correct"] for p in common])
                        for name in ("through", "returning")]
                mean = (a+b)/2
                interval = np.quantile(mean[ids].mean(axis=1), [.025, .975])
                result[method] = dict(through_correct=int(a.sum()), return_correct=int(b.sum()),
                                      balanced=float(mean.mean()), interval=interval.tolist())
                if mode == "identical" and np.any(a+b != 1):
                    raise ValueError("Identical mixtures must give exactly one correct identity")
        out[mode] = result
    return out


def run(count, workers):
    if not 1 <= count <= len(SEEDS) or not 1 <= workers <= 4:
        raise ValueError("Use 1-512 seeds and 1-4 workers")
    begin = time.perf_counter()
    jobs = [(s, d) for s in SEEDS[:count] for d in cc.DURATIONS]
    rows = defaultdict(list)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for i, (seed, duration, result) in enumerate(pool.map(trial, jobs, chunksize=2), 1):
            if seed != SEEDS.start+len(rows[duration]):
                raise ValueError("Unexpected seed order")
            rows[duration].append(result)
            if i % 128 == 0:
                print(i, "/", len(jobs), round(time.perf_counter()-begin, 2), flush=True)
    rng = np.random.default_rng(874703)
    result = dict(seeds=[SEEDS.start, SEEDS.start+count-1], durations_s=cc.DURATIONS,
                  scripts={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in map(
                      Path, (__file__, cc.__file__, va.__file__, cc.dp.__file__))},
                  numpy=np.__version__, iterations=cc.ITERATIONS,
                  results={d: summarize(t, rng) for d, t in rows.items()}, rows=rows,
                  elapsed_s=round(time.perf_counter()-begin, 3),
                  scope="Balanced identity rates on pairs where both scenarios have accurate "
                        "flank endpoints. Percentile intervals resample common pairs, separate "
                        "for each duration. Descriptive only. No real identities or labels.")
    va.DEST.mkdir(parents=True, exist_ok=True)
    va.save(va.DEST/f"identity_{count}.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--count", type=int, default=len(SEEDS))
    args = parser.parse_args()
    result = run(args.count, args.workers)
    for dur, rows in result["results"].items():
        for label, desc in rows.items():
            print(dur, label, desc["common_scored"],
                  [desc.get(k, {}).get("balanced") for k in METHODS])
    print("Elapsed seconds", result["elapsed_s"])
