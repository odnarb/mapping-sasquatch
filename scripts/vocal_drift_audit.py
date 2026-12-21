"""Stress-test a delay detector with linear drift across 1.64 s.

Run python -B scripts/vocal_drift_audit.py --local --workers 3 from the
repository root after the vocal_echo_transfer prerequisites. Omit --local
for synthetic data only. Use --phase tune or controls to run just one
phase, and --count to shorten the held-out simulation. Local processing
is offline. All outputs are private aggregates or per-seed indicators.

Every original and injected block gets the same 29-rate search. Tuning
uses the maximum score over all rates, before evaluating held-out seeds.
The baseline is the earlier frozen stationary rule. Additional comparisons
use stationary-only and multi-rate decisions retuned on identical new
development examples. Echo, spectral repetition and two oscillators are
different hypotheses. A delay score is not proof of a physical reflection.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
import math
import os
from pathlib import Path
import time
from typing import NamedTuple

if __name__ == "__main__":
    for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[name] = "1"

import numpy as np

import vocal_echo_transfer as vt

va, dp = vt.va, vt.dp
N, SR = va.N, va.SR
RATES = (0, *(v for i in range(4, 57, 4) for v in (i, -i)))
GRID = np.arange(N)
SCALES = 1-np.asarray(RATES)/(N-1)
TIMES = SCALES[:, None]*GRID
DEV = range(61000, 61096)
HOLDOUT = 84900
BATCH = 4
TUNE = {"single", "am_sidebands", "single_reverb", "dual", "dual_reverb",
        "single_echo", "single_motion", "single_motion_filtered",
        "dual_motion_shared", "dual_motion_colored9db"}
METHODS = ("frozen", "stationary", "motion")
FIELDS = ("alarm", "start", "midpoint", "path17", "veto", "rescue")


class Peak(NamedTuple):
    lag: float  # Initial delay in samples, before drift.
    drift: int  # Total change in samples across the entire block.
    score: float


def search(y):
    """Magnitude-compressed cross-correlation with time-scaled copies.

    For x(t) = a(t) + gain*a(r*t-L), compare x(t) and x(r*(t-p)).
    An isolated reflection aligns at p=L/r. Both spectra are compressed
    independently then energy-normalized. At r=1 this agrees with the
    compressed autocorrelation used in vocal_echo_audit. The same range
    of integer shifts p is searched for all rates, with zeros on overrun.
    """
    if y.shape != (N,) or not np.isfinite(y).all():
        raise ValueError("Need a finite 1.64 s mono window")
    wave = np.interp(TIMES, GRID, y-y.mean(), right=0.)
    spectra = np.fft.rfft(wave, va.FFT)
    mag = abs(spectra)
    mag[mag == 0] = 1.
    spectra /= mag**.65
    power = abs(spectra)**2
    norm = np.sqrt(2*power.sum(axis=1)-power[:, 0]-power[:, -1])
    if norm.min() <= 0:
        raise ValueError("Silent signal")
    spectra /= norm[:, None]
    corr = np.fft.irfft(spectra[0]*spectra.conj(), va.FFT)*va.FFT
    shifts = np.argmax(abs(corr[:, va.FIRST:va.LAST+1]), axis=1)+va.FIRST
    values = corr[np.arange(len(RATES)), shifts]

    def peak(k):
        return Peak(float(shifts[k]*SCALES[k]), RATES[k], float(values[k]))

    return peak(0), peak(int(np.argmax(abs(values))))


def localize(peak, actual):
    """Delay error <=1 ms at start, midpoint, and all 17 locations."""
    if actual is None:
        return False, False, False
    lag, drift, bend = actual
    t = np.linspace(0., 1., 17)
    error = peak.lag-lag+(peak.drift-drift)*t-bend*np.sin(np.pi*t)
    hit = abs(error) <= .001*SR
    return bool(hit[0]), bool(hit[8]), bool(hit.all())


def cancel(y, peak):
    """Trial inverse with signed gain and a causal interpolating delay."""
    if not peak.drift:
        return va.inverse(y, round(peak.lag))
    step = math.floor(min(peak.lag, peak.lag+peak.drift))-1
    if step < 1 or step >= N:
        raise ValueError("Bad fitted delay")
    src = GRID*(1-peak.drift/(N-1))-peak.lag
    x = y-y.mean()
    shifted = np.interp(src, GRID, x, left=0.)
    r = (x @ shifted)/max(x@x, 1e-20)
    s = (src >= 0).mean()
    if not s:
        raise ValueError("No covered samples")
    gain = np.clip(2*r/(s*(1+np.sqrt(max(0, 1-4*r*r/s)))), -.95, .95)
    out = y.astype(float, copy=True)
    for i in range(step, N, step):
        out[i:i+step] -= gain*np.interp(src[i:i+step], GRID[:i], out[:i], left=0.)
    return out


def cases(seed, shapes):
    """Use matched positive/negative blocks, including nonlinear delay."""
    rng = np.random.default_rng([seed, 842])
    base = {name: (y, ref) for name, y, ref, _ in va.cases(seed, shapes)
            if name in ("single", "nonlinear", "am_sidebands", "locked", "single_reverb",
                        "dual", "dual_reverb", "single_colored_9db")}
    for name, (y, ref) in base.items():
        if name != "single_colored_9db":
            yield name, y, ref, None

    a = base["single"][0]
    pair, truth = base["dual"]
    noise = base["single_colored_9db"][0]-va.unit(a)
    lag = int(rng.integers(round(.12*SR), round(.43*SR)))
    gain = rng.uniform(.45, .95)
    drift = rng.uniform(8, 48)*rng.choice([-1, 1])
    bend = rng.uniform(12, 24)*rng.choice([-1, 1])
    static = (lag, 0., 0.)
    motion = (lag, drift, 0.)
    curved = (lag, drift, bend)
    z = va.reflect(a, lag, gain, drift=drift)
    mixed = va.reflect(pair, lag, gain, drift=drift)
    bent_src = GRID-lag-drift*GRID/(N-1)-bend*np.sin(np.pi*GRID/(N-1))
    bent = a+gain*np.interp(bent_src, GRID, a, left=0.)
    yield "single_echo", va.reflect(a, lag, gain), None, static
    yield "single_motion", z, None, motion
    yield "single_motion_filtered", va.reflect(a, lag, gain, True, drift), None, motion
    yield "single_motion_clipped", np.tanh(1.65*z), None, motion
    yield "single_motion_colored9db", va.unit(z)+noise, None, motion
    yield "single_motion_bent", bent, None, curved
    yield "dual_echo", va.reflect(pair, lag, gain), truth, static
    yield "dual_motion_shared", mixed, truth, motion
    yield "dual_motion_one", z+(pair-a), truth, motion
    yield "dual_motion_colored9db", va.unit(mixed)+noise, truth, motion


def calibrate(rows):
    """Balance midpoint detection and rejection on known no-copy cases."""
    # Include the no-alarms operating point. Break ties conservatively.
    values = np.asarray(rows)
    strength, echo, hit = values.T
    pos = echo.astype(bool)
    cuts = np.r_[np.unique(strength), np.nextafter(strength.max(), np.inf)]
    alarm = strength >= cuts[:, None]
    correct = (alarm[:, pos] & hit[pos].astype(bool)).mean(axis=1)
    reject = (~alarm[:, ~pos]).mean(axis=1)
    score = .5*(correct+reject)
    k = int(np.flatnonzero(score == score.max())[-1])
    return dict(threshold=float(cuts[k]), dev_balanced=float(score[k]),
                midpoint=float(correct[k]), specificity=float(reject[k]))


def tune(shapes):
    rows = {"stationary": [], "motion": []}
    for n, seed in enumerate(DEV, 1):
        for name, y, _, actual in cases(seed, shapes):
            if name in TUNE:
                for method, peak in zip(rows, search(y)):
                    rows[method].append((abs(peak.score), actual is not None, localize(peak, actual)[1]))
        if n % 16 == 0:
            print("Development seeds", n, flush=True)
    return dict(frozen=dict(threshold=vt.RULE["threshold"]),
                **{k: calibrate(v) for k, v in rows.items()})


def score(y, truth, actual, rules):
    static, motion = search(y)
    events = dp.screen(y/abs(y).max(), truth=truth)["events"]
    good = [e for e in events if truth is None or e["pair_hits"] >= .8*e["frames"]]
    result = [bool(events), bool(good)]
    survivors = {}
    for key, peak in zip(METHODS, (static, static, motion)):
        alarm = abs(peak.score) >= rules[key]["threshold"]
        survive = bool(good)
        if alarm and good:
            if peak not in survivors:
                z = cancel(y, peak)
                residual = dp.screen(z/abs(z).max())["events"]
                survivors[peak] = any(va.survives(e, residual) for e in good)
            survive = survivors[peak]
        hit = [alarm and h for h in localize(peak, actual)]
        result.extend((alarm, *hit, bool(good) and not alarm, survive))
    return tuple(map(int, result))


def paired(a, b):
    """B minus A. Simultaneous Wilson bounds on the two discordance rates.

    Two 97.5% marginal intervals are combined by subtraction for a conservative
    approximate 95% interval per comparison. No familywise inference over rows.
    """
    def interval(p):
        z = 2.241402727604947
        n = len(a)
        center = (p+z*z/(2*n))/(1+z*z/n)
        radius = z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/(1+z*z/n)
        return max(0., center-radius), min(1., center+radius)

    more = int((b > a).sum())
    less = int((a > b).sum())
    lo, hi = interval(more/len(a)), interval(less/len(a))
    return dict(gained=more, lost=less, difference=(more-less)/len(a),
                ci=[round(lo[0]-hi[1], 6), round(lo[1]-hi[0], 6)])


def summarize(rows, independent=True):
    out = {}
    for label, table in rows.items():
        data = np.asarray(table)
        n = len(data)
        any_raw, raw = data[:, :2].sum(0).tolist()
        item = dict(n=n, any_raw=any_raw, raw=raw)
        values = data[:, 2:].reshape(n, len(METHODS), len(FIELDS))
        if (values[:, :, -2] > values[:, :, -1]).any() or (values[:, :, -1] > data[:, 1:2]).any():
            raise ValueError("Non-nested intervention")
        for j, method in enumerate(METHODS):
            item[method] = dict(zip(FIELDS, values[:, j].sum(0).tolist()))
        if independent:
            item["raw_ci"] = va.wilson(raw, n)
            for method in METHODS:
                for k in FIELDS:
                    item[method][k+"_ci"] = va.wilson(item[method][k], n)
            for j, method in enumerate(METHODS[:-1]):
                item["motion_minus_"+method] = {
                    k: paired(values[:, j, i], values[:, -1, i]) for i, k in enumerate(FIELDS)}
        out[label] = item
    return out


def controls(rules):
    """All original controls, plus the same static and drifting speech pairs."""
    rows, hashes = {}, {}
    for key, group, _, y, meta, spans in vt.sources():
        if key in hashes:
            raise ValueError("Repeated control key")
        hashes[key] = meta
        for start, block, reason in vt.windows(y, spans):
            if reason is not None:
                continue
            for variant, wave, lag, drift in vt.variants(key, group, start, block):
                if variant in ("original", "static", "drift"):
                    actual = (lag, drift, 0.) if lag is not None else None
                    result = score(wave, None, actual, rules)
                    rows.setdefault(group+"/"+variant, []).append(result)
        if len(hashes) % 20 == 0:
            print("Control files or mixes", len(hashes), flush=True)
    return dict(counts=summarize(rows, False), files=hashes,
                scope="Unverified histories. Dependent observations. No ground truth on originals.")


def worker(job):
    start, stop, shapes, rules = job
    rows = {}
    for seed in range(start, stop):
        for name, y, truth, actual in cases(seed, shapes):
            rows.setdefault(name, []).append(score(y, truth, actual, rules))
    return start, rows


def run(count, workers, local, phase):
    if not 1 <= workers <= 4 or not 1 <= count <= 4096:
        raise ValueError("Use 1-4 workers, 1-4096 held-out seeds")
    if phase == "controls" and not local:
        raise ValueError("Control recordings require --local")
    begin = time.perf_counter()
    prof = va.profiles(local)
    shapes = list(prof.values())
    meta = dict(dev=[DEV.start, DEV.stop-1], heldout_first=HOLDOUT, numpy=np.__version__,
                rates=list(RATES), tune_conditions=sorted(TUNE),
                scripts={p.name: vt.digest(p) for p in map(Path, (__file__, vt.__file__,
                                                                 va.__file__, dp.__file__))},
                noise={k: hashlib.sha256(v.tobytes()).hexdigest() for k, v in prof.items()})
    config = hashlib.sha256(json.dumps(meta).encode()).hexdigest()[:16]
    folder = va.DEST/"motion"/("local" if local else "pink")/config
    folder.mkdir(parents=True, exist_ok=True)
    print(folder, flush=True)
    dev = folder/"development.json"
    if dev.exists():
        prior = json.loads(dev.read_text(encoding="utf8"))
        if prior["meta"] != meta:
            raise ValueError("Changed calibration")
        rules = prior["rules"]
    else:
        rules = tune(shapes)
        va.save(dev, dict(meta=meta, rules=rules, elapsed_s=round(time.perf_counter()-begin, 3)))
    print(rules, flush=True)
    if phase == "tune":
        return
    if local and phase in ("all", "controls"):
        t0 = time.perf_counter()
        report = controls(rules)
        va.save(folder/"controls.json", dict(meta=meta, rules=rules,
                                            elapsed_s=round(time.perf_counter()-t0, 3), **report))
        print("Control rows", len(report["counts"]), flush=True)
        if phase == "controls":
            return

    def path(s):
        return folder/f"{s}-{min(s+BATCH, HOLDOUT+count)-1}.json"

    first = range(HOLDOUT, HOLDOUT+count, BATCH)
    jobs = [(s, min(s+BATCH, HOLDOUT+count), shapes, rules) for s in first if not path(s).exists()]
    if jobs:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            for n, (seed, result) in enumerate(pool.map(worker, jobs), 1):
                va.save(path(seed), result)
                if n == 1 or n % 8 == 0 or n == len(jobs):
                    print("Chunks", n, "/", len(jobs), round(time.perf_counter()-begin, 2), flush=True)
    rows = {}
    for s in first:
        for name, data in json.loads(path(s).read_text(encoding="utf8")).items():
            rows.setdefault(name, []).extend(data)
    if len(rows) != 17 or any(len(v) != count for v in rows.values()):
        raise ValueError("Incomplete run")
    report = dict(meta=meta, rules=rules, count=count, results=summarize(rows),
                  scope="Within-condition Wilson 95% intervals over held-out seeds. "
                        "Changes are paired across seeds. No multiple-test claims. "
                        "Midpoint localization within 1 ms is primary. Path17 checks "
                        "all 17 equally spaced positions. No-copy localization is undefined "
                        "and stored as zero. Dual outcomes require pitch agreement.",
                  jobs=len(jobs), elapsed_s=round(time.perf_counter()-begin, 3))
    va.save(folder/f"summary_{count}.json", report)
    for k, r in report["results"].items():
        print(k, r["raw"], r["frozen"]["rescue"], r["motion"]["rescue"], "of", r["n"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", action="store_true")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--count", type=int, default=1024)
    parser.add_argument("--phase", choices=("all", "tune", "controls", "synthetic"), default="all")
    run(**vars(parser.parse_args()))
