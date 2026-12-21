"""How often can a delayed copy imitate independent pitch motion?

From the repository root run python -B scripts/vocal_echo_audit.py --workers 3.
Add --local to color noise using shapes from low-level field audio. No original
audio, excerpts, or listening material are written. All output is private and
resumable under data/analysis/vocal/echo_audit. Set --count for a shorter run.

A lag detector is chosen on separate development seeds. Fixed controls compare
the original screen, a blanket delay veto, and a rescue test requiring the
original moving pitches to survive a trial inverse filter. A lag can coexist
with two real voices. This is a sensitivity study, not source identification
or measurement of any real site's reverberation. Background on cepstral delay:
https://www.ece.mcgill.ca/~pkabal/papers/1990/BeesC1990.pdf
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
import math
import os
from pathlib import Path
import time

if __name__ == "__main__":
    for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[name] = "1"

import numpy as np

import vocal_dual_pitch as dp


DEST = dp.OUT/"echo_audit"
SR = dp.SR
N = 26_240  # 1.64 s
T = np.arange(N)/SR
FFT = 65_536
FIRST, LAST = round(SR*.065), round(SR*.48)
DEV = range(51000, 51128)
HOLDOUT = 73000
BATCH = 8
METHODS = ("raw", "compressed", "cepstrum")


def unit(y):
    rms = np.sqrt(np.mean(y*y))
    if not np.isfinite(rms) or rms < 1e-12:
        raise ValueError("Need a non-silent signal")
    return y/rms


def voice(f, rng):
    """Sustained synthetic harmonic source with level and timbre variation."""
    h = np.arange(1, 11)
    phase = 2*np.pi*np.cumsum(f)/SR
    weights = rng.uniform(.8, 1.2, len(h))*h**(-rng.uniform(.70, 1.15))
    y = np.sin(phase[:, None]*h+rng.uniform(0, 2*np.pi, len(h))) @ weights
    amp = 1+rng.uniform(.05, .35)*np.sin(2*np.pi*T*rng.uniform(1, 4))
    return unit(y*amp + rng.normal(size=N)*10**(-rng.uniform(28, 48)/20))


def reflect(y, lag, gain, smooth=False, drift=0.):
    """Drift in samples over the clip. Smooth reflection only when specified."""
    if lag <= 0 or lag >= len(y):
        raise ValueError("Bad lag")
    echo = y
    if smooth:
        echo = np.convolve(y, [1/16, 4/16, 6/16, 4/16, 1/16], mode="same")
    if drift:
        i = np.arange(len(y))
        return y + gain*np.interp(i-lag-np.linspace(0., drift, len(y)), i, echo, left=0.)
    z = y.copy()
    z[lag:] += gain*echo[:-lag]
    return z


def reverb(y, rng):
    """One nearby reflection plus a random exponentially decaying tail."""
    ta = rng.uniform(.25, .9)
    t = T[:round(ta*SR)]
    h = rng.normal(size=len(t))*10**(-3*t/ta)
    h[t < .02] = 0
    h *= rng.uniform(.15, .45)/np.linalg.norm(h)
    h[rng.integers(60, 300)] += rng.uniform(-.5, .5)
    h[0] = 1
    return np.fft.irfft(np.fft.rfft(y, FFT)*np.fft.rfft(h, FFT), FFT)[:len(y)]


def color_shape(y):
    """Median power spectrum of quieter, nonsilent 64 ms frames."""
    x = np.lib.stride_tricks.sliding_window_view(y, 1024)[::512]
    energy = (x*x).mean(axis=1)
    useful = energy > 1e-8
    if useful.sum() < 50:
        raise ValueError("Not enough nonsilent frames")
    low = x[useful & (energy <= np.quantile(energy[useful], .20))]
    p = abs(np.fft.rfft((low-low.mean(axis=1, keepdims=True))*np.hanning(1024)))**2
    spectrum = np.median(p, axis=0)
    if np.max(spectrum) <= 0:
        raise ValueError("No non-DC power in selected frames")
    return np.sqrt(np.maximum(spectrum/spectrum.max(), 1e-5))


def profiles(local):
    if not local:
        return {"pink": 1/np.sqrt(np.arange(513)+1.)}
    results = {}
    for row in dp.rows(dp.OUT/"inventory.csv"):
        if row["role"] not in ("target", "field"):
            continue
        path = dp.ROOT/row["path"]
        path.resolve().relative_to(dp.ROOT.resolve())
        if hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
            raise ValueError("Stale inventory")
        results[row["id"]] = color_shape(dp.decode(path, int(row["selected_channel"])))
    if not results:
        raise ValueError("No local noise profiles")
    return results


def colored(white, shape):
    amp = np.interp(np.linspace(0, 1, len(white)//2+1), np.linspace(0, 1, len(shape)), shape)
    return unit(np.fft.irfft(np.fft.rfft(white)*amp, len(white)))


def cases(seed, shapes):
    """Pair every transformation on the same underlying sources and noise."""
    rng = np.random.default_rng(seed)
    phase = rng.uniform(0, 2*np.pi)
    base = rng.uniform(150, 225)
    f = base*(1+rng.uniform(.14, .24)*np.sin(2*np.pi*rng.uniform(.85, 1.4)*T+phase))
    g = base*rng.uniform(1.28, 1.81)*(1+rng.uniform(.10, .19) *
                                         np.sin(2*np.pi*rng.uniform(.65, 1.65)*T+rng.uniform(0, 6)))
    a, b = voice(f, rng), voice(g, rng)
    truth = np.column_stack((f, g))
    pair = a+b
    shape = shapes[seed % len(shapes)]
    white = unit(rng.normal(size=N))
    noise = colored(white, shape)
    lag = int(rng.integers(round(.12*SR), round(.43*SR)))
    gain = float(rng.uniform(.45, .95))
    ae, be = reflect(a, lag, gain), reflect(b, lag, gain)
    a_reverb, b_reverb = reverb(a, rng), reverb(b, rng)
    yield "single", a, None, None
    yield "nonlinear", np.tanh(2.5*a + .4*a*a), None, None
    yield "am_sidebands", a*(1+.92*np.sin(2*np.pi*rng.uniform(25, 90)*T)), None, None
    yield "locked", a + voice(f*1.67, rng), None, None
    yield "single_reverb", a_reverb, None, None
    yield "single_echo", ae, None, lag
    yield "single_echo_inverted", reflect(a, lag, -gain), None, lag
    yield "single_echo_filtered", reflect(a, lag, gain, smooth=True), None, lag
    yield "single_echo_drift", reflect(a, lag, gain, drift=rng.uniform(8, 48)), None, lag
    yield "single_echo_clipped", np.tanh(ae*1.65), None, lag
    yield "single_echo_reverb", reflect(a_reverb, lag, gain), None, lag
    yield "dual", pair, truth, None
    yield "dual_weak", a+.25*b, truth, None
    yield "dual_reverb", a_reverb+b_reverb, truth, None
    yield "dual_echo_shared", ae+be, truth, lag
    yield "dual_echo_one", ae+b, truth, lag
    yield "dual_echo_separate", ae+reflect(b, int(rng.integers(2200, 6500)), gain), truth, lag
    yield "dual_echo_reverb", reflect(a_reverb+b_reverb, lag, gain), truth, lag
    # Fixed delays hold the copy strength at 0.85. Other echoes use the
    # seed-specific lag and gain above. These rows are sensitivity checks.
    for ms in (100, 200, 300, 400):
        delay = round(ms*SR/1000)
        yield f"single_echo_{ms}ms", reflect(a, delay, .85), None, delay
    for db in (18, 9, 0):
        for name, y, actual, delay in (
            ("single", a, None, None), ("single_echo", ae, None, lag),
            ("dual", pair, truth, None), ("dual_echo", ae+be, truth, lag),
        ):
            yield f"{name}_colored_{db}db", unit(y)+noise*10**(-db/20), actual, delay
    yield "single_echo_white_9db", unit(ae)+white*10**(-9/20), None, lag
    yield "dual_white_9db", unit(pair)+white*10**(-9/20), truth, None


def lags(y):
    """Search three transformed spectra. All scores describe a single delay."""
    x = y-y.mean()
    power = abs(np.fft.rfft(x, FFT))**2
    if power.max() == 0:
        raise ValueError("Silent input")
    transformed = np.stack([power, power**.35, np.log(power + power.max()*1e-9)])
    curves = np.fft.irfft(transformed, FFT, axis=1)
    curves[:2] /= curves[:2, :1]
    return [(i, float(row[i])) for row in curves
            for i in [int(abs(row[FIRST:LAST+1]).argmax())+FIRST]]


def tune(shapes):
    """Select the best lag test on development seeds, before pitch scoring.

    Use noisy and clean paired single-source and two-source inputs. Reward a
    detected direct echo only within 1 ms, and reward silence on no-delay rows.
    """
    outputs, truth = [], []
    for seed in DEV:
        for name, y, _, lag in cases(seed, shapes):
            if name in ("single", "nonlinear", "locked", "single_reverb", "dual", "dual_reverb",
                        "single_echo", "single_echo_filtered", "single_echo_inverted",
                        "single_echo_reverb", "dual_echo_shared", "dual_echo_reverb",
                        "single_colored_9db", "single_echo_colored_9db",
                        "dual_colored_9db", "dual_echo_colored_9db"):
                outputs.append(lags(y))
                truth.append(lag or 0)
    d = np.asarray(truth)
    grid = np.array(outputs)
    results = []
    for i, method in enumerate(METHODS):
        delay, amplitude = grid[:, i, :].T
        right = abs(delay-d) <= .001*SR
        cuts = np.unique(np.abs(amplitude))
        fire = abs(amplitude) >= cuts[:, None]
        accuracy = .5*((fire[:, d > 0] & right[d > 0]).mean(1) + (~fire[:, d == 0]).mean(1))
        chosen = int(np.flatnonzero(accuracy == accuracy.max())[-1])
        results.append(dict(method=method, index=i, threshold=float(cuts[chosen]),
                            dev_balanced=float(accuracy[chosen])))
    return max(results, key=lambda r: r["dev_balanced"]), results

def inverse(y, lag):
    """Trial inverse comb for one stationary copy, gain limited to 0.95.

    Estimate gain from the raw lag correlation r using r = s*g/(1+s*g*g),
    with s the fractional overlap. This assumes a stationary source with
    negligible dry correlation at one and two delays. It can fail badly.
    """
    if lag <= 0 or lag >= len(y):
        raise ValueError("Bad lag")
    x = y-y.mean()
    r = (x[:-lag] @ x[lag:])/max(x@x, 1e-20)
    s = 1-lag/len(x)
    gain = np.clip(2*r/(s*(1+np.sqrt(max(0, 1-4*r*r/s)))), -.95, .95)
    output = y.astype(float, copy=True)
    for i in range(lag, len(y), lag):
        block = output[i:i+lag]
        block -= gain*output[i-lag:i-lag+len(block)]
    return output


def survives(event, residual):
    """Same pitches on at least half the original frames after cancellation."""
    start = round(event["start_s"]*SR/dp.HOP)
    for candidate in residual:
        j = round(candidate["start_s"]*SR/dp.HOP)
        i0, j0 = max(j-start, 0), max(start-j, 0)
        length = min(event["frames"]-i0, candidate["frames"]-j0)
        if 2*length < event["frames"]:
            continue
        one = np.array(event["trace_hz"][i0:i0+length])
        two = np.array(candidate["trace_hz"][j0:j0+length])
        agree = (abs(1200*np.log2(one/two)) <= 50).all(1)
        if 2*agree.sum() >= event["frames"]:
            return True
    return False


def trial(y, truth, expected, rule):
    lag, strength = lags(y)[rule["index"]]
    flagged = abs(strength) >= rule["threshold"]
    accurate = expected is not None and flagged and abs(lag-expected) <= .001*SR
    events = dp.screen(y/abs(y).max(), truth=truth)["events"]
    if flagged and events:
        cleaned = inverse(y, lag)
        residual = dp.screen(cleaned/abs(cleaned).max())["events"]
        retained = [e for e in events if survives(e, residual)]
    else:
        retained = events

    def good(rows):
        if truth is None:
            return bool(rows)
        return any(e["pair_hits"] >= .8*e["frames"] for e in rows)

    # Count every raw and retained flag, even when a two-source run is
    # mistuned. The three primary counts require pitch agreement on dual rows.
    hit = good(events)
    return tuple(map(int, (flagged, accurate, bool(events), bool(retained),
                           hit, hit and not flagged, good(retained))))


def worker(job):
    start, stop, rules, shapes = job
    outputs = {}
    for seed in range(start, stop):
        for name, y, truth, delay in cases(seed, shapes):
            result = trial(y, truth, delay, rules)
            outputs.setdefault(name, []).append(result)
    return start, outputs


def wilson(n, total):
    if total == 0:
        return None
    z = 1.959963984540054
    p = n/total
    center = (p+z*z/(2*total))/(1+z*z/total)
    err = z*math.sqrt((p*(1-p)+z*z/(4*total))/total)/(1+z*z/total)
    return [round(center-err, 6), round(center+err, 6)]


def summarize(records):
    """Wilson 95% intervals across seeds. Every strategy is nested in raw.

    The paired change for each strategy is therefore a binomial count of
    prevented false alarms or lost correct detections, per synthetic clip.
    """
    out = {}
    for name, values in records.items():
        a = np.array(values, dtype=int)
        if np.any(a[:, 5] > a[:, 6]) or np.any(a[:, 6] > a[:, 4]):
            raise ValueError("Non-nested decisions")
        counts = a.sum(0).tolist()
        n = len(a)
        item = dict(n=n, dual=name.startswith("dual"), lag_flags=counts[0],
                    lag_at_primary=counts[1], any_raw=counts[2], any_rescue=counts[3])
        for k, label in enumerate(("raw", "veto", "rescue"), start=4):
            item[label] = counts[k]
            item[label+"_ci"] = wilson(counts[k], n)
            if k > 4:
                item[label+"_removed"] = counts[4]-counts[k]
                item[label+"_removed_ci"] = wilson(counts[4]-counts[k], n)
        out[name] = item
    return out


def save(path, value):
    temp = path.with_suffix(".part")
    temp.write_text(json.dumps(value, indent=1, allow_nan=False)+"\n", encoding="utf8")
    temp.replace(path)


def run(count, workers, local):
    if not 1 <= workers <= 4 or not 1 <= count <= 4096:
        raise ValueError("Use 1-4 workers and 1-4096 held-out seeds")
    begin = time.perf_counter()
    folder = DEST/("local" if local else "pink")
    folder.mkdir(parents=True, exist_ok=True)
    prof = profiles(local)
    shapes = list(prof.values())
    meta = dict(dev=[DEV.start, DEV.stop-1], heldout_first=HOLDOUT,
                numpy=np.__version__, scripts={p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                for p in [Path(__file__), Path(dp.__file__)]},
                noise={k: hashlib.sha256(v.tobytes()).hexdigest() for k, v in prof.items()})
    # Separate differently versioned runs. Each chunk holds all paired
    # conditions for the same seeds. Never pool chunks across configurations.
    folder /= hashlib.sha256(json.dumps(meta).encode()).hexdigest()[:16]
    folder.mkdir(exist_ok=True)
    tuning = folder/"development.json"
    if tuning.exists():
        check = json.loads(tuning.read_text(encoding="utf8"))
        if check["meta"] != meta:
            raise ValueError("Incompatible calibration")
        rule = check["rule"]
    else:
        rule, candidates = tune(shapes)
        save(tuning, dict(meta=meta, rule=rule, candidates=candidates))
    print(folder, rule, flush=True)
    first = range(HOLDOUT, HOLDOUT+count, BATCH)

    def file(start):
        return folder/f"{start}-{min(start+BATCH, HOLDOUT+count)-1}.json"

    jobs = [(s, min(s+BATCH, HOLDOUT+count), rule, shapes) for s in first if not file(s).is_file()]
    if jobs:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            for i, (seed, results) in enumerate(pool.map(worker, jobs), 1):
                save(file(seed), results)
                if i == 1 or i % 8 == 0 or i == len(jobs):
                    elapsed = round(time.perf_counter()-begin, 2)
                    print("chunks", i, "/", len(jobs), "seconds", elapsed, flush=True)
    records = {}
    for start in first:
        for key, rows in json.loads(file(start).read_text(encoding="utf8")).items():
            records.setdefault(key, []).extend(rows)
    if len(records) != 36 or any(len(v) != count for v in records.values()):
        raise ValueError("Incomplete checkpoint")
    report = dict(meta=meta, rule=rule, seeds=count, conditions=summarize(records),
                  execution_s=round(time.perf_counter()-begin, 3), computed_chunks=len(jobs),
                  scope="Wilson 95% descriptive intervals across independent seeds within "
                        "each condition. Paired conditions share seeds. No field labels. "
                        "Single/locked rows count alarms. Dual rows require pitch agreement.")
    save(folder/f"summary_{count}.json", report)
    return report


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--local", action="store_true")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--count", type=int, default=1024)
    args = ap.parse_args()
    result = run(**vars(args))
    for label, r in result["conditions"].items():
        print(label, r["raw"], r["veto"], r["rescue"], "of", r["n"])
