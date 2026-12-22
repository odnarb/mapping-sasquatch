"""Counterbalanced crossing and separated glides. No recordings needed.

Run python -B scripts/vocal_crossing_controls.py --workers 3 from repo root.
Every isolated signal occurs in both two-source conditions. Crossing and
spacing change together by design. The production pitch screen sorts each
frame by frequency and makes no identity claim. Here we measure the cost
of inferring identity from that order, plus two exploratory alternatives.
Known midpoint and duration give favorable anchor timing. Neither is known
in unscripted recordings. Spectral and tracking errors can prevent scoring.
"""
import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import time

if __name__ == "__main__":
    for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[name] = "1"

import numpy as np

import vocal_echo_audit as va

dp = va.dp
SEEDS = range(103100, 103612)
DURATIONS = (.36, .72, 1.20)
T = (np.arange(va.N)-va.N//2)/va.SR
FRAME = np.arange(0, va.N-dp.WINDOW+1, dp.HOP)
CENTER = FRAME+dp.WINDOW//2
PAIRS = {"crossing": ((0, 1), (2, 3)), "separated": ((0, 3), (2, 1))}
ITERATIONS = 3000


def glide(f0, span, duration, amplitudes, offsets):
    """Exact continuous pitch in cents per glide. Phase aligned at t=0."""
    beta = np.log(2)*span/(1200*duration)
    t = np.clip(T, -duration/2, duration/2)
    f = f0*np.exp(beta*t)
    phase = 2*np.pi*f0*np.expm1(beta*t)/beta
    h = np.arange(1, len(amplitudes)+1)
    amp = np.sin(np.pi/2*np.clip((duration/2-abs(T))/.015, 0, 1))**2
    y = amp*(np.sin(phase[:, None]*h+offsets) @ amplitudes)
    return y, f


def nonidentifiable():
    """Equal radiated waveforms despite opposite post-contact assignments.

    Both component values and instantaneous frequencies coincide at the
    contact. Reassigning complete continuations at that sample changes
    source labels and frequency derivatives while preserving the mixture.
    """
    h = np.arange(1., 9.)
    a, p = glide(190., 540., .72, 1/h, .2*h)
    b, q = glide(190., -510., .72, 1/h, .2*h)
    left, right = np.where(T < 0, a, b), np.where(T < 0, b, a)
    if not np.array_equal(a+b, left+right):
        raise ValueError("Expected identical sums")
    return dict(max_sum_difference=float(abs((a+b)-(left+right)).max()),
                max_component_change=float(abs(a-left).max()),
                midpoint_hz=[float(p[va.N//2]), float(q[va.N//2])],
                scope="A constructed ambiguity. No claim about a real emitter.")


def sources(seed, duration):
    rng = np.random.default_rng(seed)
    base = rng.uniform(140, 185)
    high = base*2**(rng.uniform(980, 1180)/1200)
    up, down = rng.uniform(480, 620, 2)
    h = np.arange(1., 11.)
    result = []
    for f0, span in ((base, up), (base, -down), (high, up), (high, -down)):
        weights = h**(-rng.uniform(.70, 1.05))*rng.uniform(.6, 1.4, len(h))
        z, frequency = glide(f0, span, duration, weights, rng.uniform(0, 2*np.pi, len(h)))
        y = z/np.sqrt(np.mean(z[abs(T) < duration/2]**2))
        result.append((y, frequency[CENTER]))
    # Same waveform in all conditions. Nominal SNR is 24 dB per active voice.
    return result, va.unit(rng.normal(size=va.N))*10**(-24/20)


def signature(y, frames, estimated):
    """Median relative log amplitudes of the first six inferred harmonics."""
    traces = []
    for i in frames:
        x = y[FRAME[i]:FRAME[i]+dp.WINDOW]
        mag = abs(np.fft.rfft((x-x.mean())*dp.TAPER, dp.FFT))
        freq = estimated[i, :2, None]*np.arange(1, 7)
        amp = np.interp(freq, np.fft.rfftfreq(dp.FFT, 1/dp.SR), mag)
        v = np.log(np.maximum(amp, 1.e-8))
        traces.append(v-v.mean(axis=1, keepdims=True))
    return np.median(traces, axis=0)


def prefer_swap(before, after):
    return bool(((before-after[::-1])**2).sum() < ((before-after)**2).sum())


def identity(y, estimated, truth, hit, duration):
    """No detector feedback from ground truth. Score alignment only afterward.

    Select the three nearest usable estimates on each outer flank, at least
    22.5% of duration away from the known midpoint. The linear extrapolator
    requires two pre estimates. All methods share that denominator. Endpoints
    are the last pre and first post estimates. Report when either is mistuned.
    """
    t = T[CENTER]
    valid = (estimated[:, 0] > 0) & (abs(t) <= duration/2-.015)
    pre = np.flatnonzero(valid & (t <= -.225*duration))[-3:]
    post = np.flatnonzero(valid & (t >= .225*duration))[:3]
    row = dict(both_flanks=int(bool(len(pre) and len(post))), history=0, scored=0,
               swap_required=0, rank_wrong=0, slope_wrong=0, timbre_wrong=0,
               slope_correct=0, rank_correct=0, timbre_correct=0)
    if len(pre) < 2 or not len(post):
        return row
    row["history"] = 1
    cp = 1200*np.log2(estimated[pre, :2])
    x = t[pre]-t[pre].mean()
    slope = x@cp/(x@x)
    forecast = cp.mean(axis=0)+slope*(t[post[0]]-t[pre].mean())
    decisions = dict(rank=False,
                     slope=prefer_swap(forecast, 1200*np.log2(estimated[post[0], :2])),
                     timbre=prefer_swap(signature(y, pre, estimated), signature(y, post, estimated)))
    if not (hit[pre[-1]] and hit[post[0]]):
        return row
    need_swap = np.argmin(truth[pre[-1]]) != np.argmin(truth[post[0]])
    row.update(scored=1, swap_required=int(need_swap))
    for name, swapped in decisions.items():
        row[name+"_wrong"] = int(swapped != need_swap)
        row[name+"_correct"] = int(swapped == need_swap)
    return row


def evaluate(y, truth, duration):
    track = dp.estimate(y/abs(y).max())
    events = dp.runs(track)
    result = dict(raw=int(bool(events)))
    if truth is None:
        return result
    target = np.sort(truth, axis=1)
    active = abs(T[CENTER]) <= duration/2-.015
    eligible = active & (target[:, 1] >= 1.12*target[:, 0])
    error = abs(1200*np.log2(np.maximum(1., track[:, :2])/target))
    hit = eligible & (error <= 50).all(axis=1)
    correct = False
    for e in events:
        start = round(e["start_s"]*dp.SR/dp.HOP)
        if hit[start:start+e["frames"]].sum() >= .8*e["frames"]:
            correct = True
    result.update(active=int(active.sum()), eligible=int(eligible.sum()), hits=int(hit.sum()),
                  supported=int(correct), **identity(y, track, truth, hit, duration))
    return result


def trial(job):
    seed, duration = job
    voices, noise = sources(seed, duration)
    rows = defaultdict(list)
    for y, _ in voices:
        rows["single"].append(evaluate(y+noise, None, duration))
    for mode, assignments in PAIRS.items():
        for i, j in assignments:
            a, p = voices[i]
            b, q = voices[j]
            result = evaluate(a+b+noise, np.column_stack((p, q)), duration)
            if result["swap_required"] != (result["scored"] if mode == "crossing" else 0):
                raise ValueError("Mismatched geometric condition")
            rows[mode].append(result)
    return seed, duration, dict(rows)


def aggregate(by_seed):
    return {key: np.array([sum(r[key] for r in samples) for samples in by_seed])
            for key in by_seed[0][0]}


def summary(records, rng):
    """Resample complete seeds, keeping each quartet of voices together."""
    n = len(records)
    draws = rng.integers(0, n, size=(ITERATIONS, n))
    counts = {}
    metrics = {}
    for mode in ("single", "crossing", "separated"):
        columns = aggregate([s[mode] for s in records])
        total = len(records[0][mode])
        counts[mode] = dict(n=n*total, **{k: int(v.sum()) for k, v in columns.items()})
        metrics[mode] = {}
        if mode != "single":
            for key in ("supported", "scored", "rank_correct", "slope_correct", "timbre_correct"):
                metrics[mode][key] = columns[key]/total
            if any(counts[mode]["scored"] != counts[mode][a+"_wrong"]+counts[mode][a+"_correct"]
                   for a in ("rank", "slope", "timbre")):
                raise ValueError("Inconsistent assignment counts")
    delta = {}
    for label, row in metrics["crossing"].items():
        diff = row-metrics["separated"][label]
        low, high = np.quantile(diff[draws].mean(axis=1), [.025, .975])
        delta[label] = dict(value=float(diff.mean()), interval=[float(low), float(high)])
    return dict(counts=counts, crossing_minus_separated=delta)


def run(count, workers):
    if not 1 <= workers <= 4 or not 1 <= count <= len(SEEDS):
        raise ValueError("Use 1-4 workers and 1-512 seeds")
    begin = time.perf_counter()
    records = defaultdict(list)
    jobs = [(s, duration) for s in SEEDS[:count] for duration in DURATIONS]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for i, (seed, duration, trials) in enumerate(pool.map(trial, jobs, chunksize=2), 1):
            if seed != SEEDS.start+len(records[duration]):
                raise ValueError("Unpaired simulation")
            records[duration].append(trials)
            if i % 96 == 0:
                print(i, "/", len(jobs), round(time.perf_counter()-begin, 2), flush=True)
    rng = np.random.default_rng(884339)
    out = dict(seeds=[SEEDS.start, SEEDS.start+count-1], durations_s=DURATIONS,
               example=nonidentifiable(), iterations=ITERATIONS, numpy=np.__version__,
               scripts={p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in map(Path, (__file__, va.__file__, dp.__file__))},
               results={dur: summary(rows, rng) for dur, rows in records.items()},
               rows=records, elapsed_s=round(time.perf_counter()-begin, 3),
               scope="Bootstrap intervals for paired mean rate differences by seed. "
                     "Descriptive only, no multiple-testing inference. Correct means "
                     "correctly recovered flank endpoints AND correct linking. Identity "
                     "assignments are hypothetical, independent of dual pitch flags.")
    va.DEST.mkdir(parents=True, exist_ok=True)
    va.save(va.DEST/f"crossing_{count}.json", out)
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--count", type=int, default=len(SEEDS))
    opt = parser.parse_args()
    report = run(opt.count, opt.workers)
    for duration, value in report["results"].items():
        print(duration, value["counts"])
    print("Elapsed seconds", report["elapsed_s"])
