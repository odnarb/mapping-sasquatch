"""Synthetic LPC audit inspired by Fitch et al. (2025), Fig. 2.
https://doi.org/10.1186/s12915-025-02188-w

Run python -B scripts/vocal_formant_audit.py from the checkout root.
This checks four known digital pole pairs and a pole-free control. The open
filter borrows F1=860 Hz and the 150/550 Hz comparison from the review.
Other values are illustrative, not a reproduction of its exact filter.
No field inputs, speaker attributes or anatomical estimates.
"""
import csv
import json
import os

if __name__ == "__main__":
    for name in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
        os.environ[name] = "1"

import numpy as np
from vocal_scan import OUT


DEST = OUT / "formant_audit"
RATE = 12000
ORDERS = (8, 10, 14, 18)
WINDOWS = (30, 80)
SHAPES = {"uniform": (500, 1500, 2500, 3500), "open": (860, 1350, 2900, 3900),
          "front": (310, 2220, 3000, 3600), "rounded": (350, 900, 2350, 3450)}
STRESS = {"shifted": (475, 1375, 2700, 3550), "close": (640, 1020, 2870, 3140)}
BW = (70, 90, 130, 150)
WIDE = (110, 170, 200, 260)
PITCHES = (80, 150, 250, 400, 550, 740)
OTHER_PITCHES = (90, 180, 320, 470, 670)
SPEEDS = {"clean": 1., "noise12": 1., "echo": 1., "slow": .9, "fast": 1.1}
PRE = .97


def synth(poles, widths, f0, seed, condition="clean", locked=False):
    """Steady state of a cascade of second-order resonators, one second.

    Evaluate the filter at ORIGINAL partial frequencies. Move the filtered
    partials, amplitudes unchanged, for exact constant playback-rate errors.
    Source harmonics stop at 5300 Hz to leave room below Nyquist. A separate
    random-phase broadband source uses reciprocal pre-emphasis as its tilt.
    """
    speed = SPEEDS[condition]
    rng = np.random.default_rng(seed)
    if f0:
        hz = np.arange(f0, 5301, f0)
        source = (hz / f0) ** (-1.25 if locked else -1.)
        phase = -np.pi/2 if locked else rng.uniform(-np.pi, np.pi, len(hz))
    else:
        if speed != 1:
            raise ValueError("Broadband control has no playback condition")
        hz = np.arange(1, RATE//2)
        source = 1 / np.abs(1 - PRE*np.exp(-2j*np.pi*hz/RATE))
        phase = rng.uniform(-np.pi, np.pi, len(hz))
    output = hz * speed
    bins = np.rint(output).astype(int)
    if len(bins) == 0 or not np.allclose(output, bins, atol=1e-8, rtol=0) or bins[-1] >= RATE//2:
        raise ValueError("Use integer output Hz below Nyquist")
    delay = np.exp(-2j*np.pi*hz / RATE)
    response = source * np.exp(1j*phase)
    for f, width in zip(poles, widths, strict=True):
        radius = np.exp(-np.pi*width/RATE)
        response /= 1 - 2*radius*np.cos(2*np.pi*f/RATE)*delay + (radius*delay)**2
    spectrum = np.zeros(RATE//2 + 1, dtype=complex)
    spectrum[bins] = response
    y = np.fft.irfft(spectrum)
    y /= np.sqrt(np.mean(y*y))
    if condition == "echo":
        y = y + .65*np.roll(y, 88) + .35*np.roll(y, 211)
    elif condition == "noise12":
        noise = rng.standard_normal(RATE)
        y += noise * 10**(-12/20) / np.sqrt(np.mean(noise*noise))
    return y


def pitch(frame):
    """Earliest strong normalized autocorrelation peak, no target pitch input."""
    x = frame - frame.mean()
    if not np.any(x):
        return None
    lo, hi = RATE//950, min(RATE//65, len(x)//2)
    if hi <= lo + 2:
        return None
    lag = np.arange(lo, hi+1)
    xy = np.correlate(x, x, "full")[len(x)-1 + lag]
    energy = np.r_[0., np.cumsum(x*x)]
    ac = xy / np.sqrt(np.maximum(1e-20, energy[len(x)-lag] * (energy[-1] - energy[lag])))
    idx = np.flatnonzero((ac[1:-1] > ac[:-2]) & (ac[1:-1] >= ac[2:])) + 1
    if not len(idx):
        return None
    strong = idx[ac[idx] >= max(.65, .92*ac[idx].max())]
    return RATE / int(lag[strong[0]]) if len(strong) else None


def lpc(frame, orders=ORDERS):
    """Unconstrained autocorrelation LPC. Select four lowest eligible pairs."""
    x = (frame[1:] - PRE*frame[:-1]) * np.hanning(len(frame)-1)
    if len(x) <= max(orders) or not np.isfinite(x).all():
        raise ValueError("Expected a finite analysis frame longer than the LPC order")
    corr = np.correlate(x, x, "full")[len(x)-1:len(x)+max(orders)]
    if corr[0] <= 1e-20:
        return dict.fromkeys(orders)
    corr = corr / corr[0]
    corr[0] += 1e-8
    estimates = {}
    for n in orders:
        lag = np.arange(n)
        coef = np.linalg.solve(corr[np.abs(lag[:, None] - lag)], -corr[1:n+1])
        roots = np.roots(np.r_[1., coef])
        roots = roots[roots.imag > 0]
        hz = np.angle(roots) * RATE/(2*np.pi)
        width = -np.log(np.abs(roots)) * RATE/np.pi
        keep = (hz >= 100) & (hz <= 5000) & (width >= 1) & (width <= 600)
        found = np.sort(hz[keep])
        estimates[n] = found[:4] if len(found) >= 4 else None
    return estimates


def tolerance(hz):
    return np.maximum(50., .05*np.asarray(hz))


def methods(estimates, measured_f0):
    """Gates always return order 10 unchanged or decline it. No truth inputs."""
    for n in ORDERS:
        yield f"lpc{n}", estimates[n]
    base = estimates[10]
    stable = base is not None and all(
        estimates[n] is not None and np.all(np.abs(estimates[n] - base) <= tolerance(base))
        for n in (8, 14))
    dense = base is not None and measured_f0 is not None and measured_f0 <= .4*base[0]
    yield "stable", base if stable else None
    yield "low_pitch", base if dense else None
    yield "both", base if stable and dense else None


def spacing(hz):
    """Least-squares slope through the origin vs half-odd resonance index."""
    index = np.arange(4) + .5
    return float(np.dot(index, hz) / np.dot(index, index))


def transfer_checks():
    """Independent polynomial representation and 1 Hz envelope-peak check.

    A digital pole pair need not give a distinct maximum when two resonances
    are close. The target in this audit remains the digital pole frequency.
    """
    results = {}
    for name, truth in (SHAPES | STRESS).items():
        widths = BW if name in SHAPES else WIDE
        roots = np.exp(np.pi*(2j*np.asarray(truth)-np.asarray(widths))/RATE)
        polynomial = np.poly(np.r_[roots, roots.conjugate()])
        recovered = np.roots(polynomial)
        positive = np.sort(np.angle(recovered[recovered.imag > 0])*RATE/(2*np.pi))
        z = np.exp(2j*np.pi*np.arange(RATE//2)/RATE)
        magnitude = 1 / np.abs(np.polyval(polynomial, z))
        peaks = np.flatnonzero((magnitude[1:-1] > magnitude[:-2]) &
                               (magnitude[1:-1] >= magnitude[2:])) + 1
        results[name] = dict(max_pole_difference_hz=float(np.max(np.abs(positive - truth))),
                             transfer_peaks_hz=peaks.tolist())
    return results


def measure(estimate, truth, speed, f0):
    """Score against playback-shifted poles. Also retain original-scale bias."""
    result = dict(returned=estimate is not None, accurate=None, mae_hz=None,
                  spacing_error_pct=None, original_bias_pct=None,
                  far_from_harmonic=0, attracted=0)
    if estimate is None or not len(truth):
        return result
    target = np.asarray(truth) * speed
    error = np.abs(estimate - target)
    result.update(accurate=bool(np.all(error <= tolerance(target))),
                  mae_hz=float(error.mean()),
                  spacing_error_pct=100*(spacing(target)/spacing(estimate) - 1),
                  original_bias_pct=100*(spacing(truth)/spacing(estimate) - 1))
    if f0:
        fundamental = speed*f0

        def near(x):
            return np.abs(x - fundamental*np.maximum(1., np.round(x/fundamental)))

        far = near(target) > 50
        result.update(far_from_harmonic=int(far.sum()),
                      attracted=int((far & (near(estimate) <= 25)).sum()))
    return result


def trials():
    # Pair the random phases across filters and distortions. The second grid
    # changes shapes, bandwidths, pitches, source tilt and phase convention.
    grids = [
        ("main", SHAPES, BW, PITCHES, range(7110, 7118), False),
        ("stress", STRESS, WIDE, OTHER_PITCHES, [8120], True),
        ("broadband", SHAPES, BW, [0], range(9110, 9118), False),
        ("no_poles", {"none": ()}, (), PITCHES, range(10110, 10118), False),
    ]
    for grid, shapes, widths, pitches, seeds, locked in grids:
        for name, truth in shapes.items():
            for f0 in pitches:
                for seed in seeds:
                    for condition, speed in SPEEDS.items():
                        if not f0 and speed != 1:
                            continue
                        y = synth(truth, widths, f0, seed, condition, locked)
                        for ms in WINDOWS:
                            half = RATE*ms//2000
                            frame = y[RATE//2-half:RATE//2+half]
                            detected = pitch(frame)
                            for method, found in methods(lpc(frame), detected):
                                info = measure(found, truth, speed, f0)
                                yield dict(grid=grid, shape=name, f0=f0, seed=seed,
                                           condition=condition, speed=speed, window_ms=ms,
                                           method=method, measured_f0=detected,
                                           **{f"f{i+1}": float(found[i]) if found is not None else None
                                              for i in range(4)}, **info)


def summarize(rows):
    reported = [r for r in rows if r["returned"]]
    scored = [r for r in reported if r["accurate"] is not None]
    correct = sum(r["accurate"] for r in scored)
    far = sum(r["far_from_harmonic"] for r in scored)
    attracted = sum(r["attracted"] for r in scored)
    measured = [r for r in rows if r["measured_f0"] and r["f0"]]
    pitch_correct = sum(abs(r["measured_f0"]/(r["speed"]*r["f0"])-1) <= .05 for r in measured)

    def median(key, absolute=False):
        if not scored:
            return None
        values = [r[key] for r in scored]
        return float(np.median(np.abs(values) if absolute else values))

    return dict(n=len(rows), reported=len(reported), coverage=len(reported)/len(rows),
                scored=len(scored), correct=correct,
                precision=correct/len(scored) if scored else None,
                correct_fraction=correct/len(rows) if rows[0]["grid"] != "no_poles" else None,
                median_mae_hz=median("mae_hz"),
                median_abs_spacing_error_pct=median("spacing_error_pct", True),
                median_original_bias_pct=median("original_bias_pct"),
                far_from_harmonic=far, attracted=attracted,
                attracted_fraction=attracted/far if far else None,
                pitch_detected=len(measured), pitch_within_5pct=pitch_correct)


def groups(rows):
    table = {}
    for r in rows:
        fixed = (r["grid"], r["window_ms"], r["method"], r["condition"])
        for shape, f0 in (("all", "all"), ("all", r["f0"]), (r["shape"], r["f0"])):
            table.setdefault(fixed + (shape, f0), []).append(r)
    keys = ["grid", "window_ms", "method", "condition", "shape", "f0"]
    return [dict(zip(keys, key), **summarize(items)) for key, items in table.items()]


def paired_speed(rows):
    """Compare estimates for the same phase, pitch and filter at all three speeds."""
    by_trial = {}
    for r in rows:
        if (r["grid"] == "main" and r["returned"] and r["window_ms"] == 80
                and r["condition"] in ("clean", "slow", "fast")):
            key = r["method"], r["shape"], r["f0"], r["seed"]
            by_trial.setdefault(key, {})[r["condition"]] = spacing([r[f"f{i}"] for i in range(1, 5)])
    methods_seen = sorted({key[0] for key in by_trial})
    result = {}
    for method in methods_seen:
        common = [v for key, v in by_trial.items() if key[0] == method and len(v) == 3]
        result[method] = dict(paired=len(common))
        for condition in ("slow", "fast"):
            shift = [100*(v["clean"]/v[condition]-1) for v in common]
            result[method][condition] = np.quantile(shift, [.1, .5, .9]).tolist() if shift else None
    return result


def noise_sweep(seeds=range(12110, 12118)):
    """Post-hoc low-F0 sensitivity on fresh phases and paired external noise."""
    cells = {}
    for truth in SHAPES.values():
        for f0 in (80, 150, 250):
            for seed in seeds:
                dry = synth(truth, BW, f0, seed)
                noise = synth(truth, BW, f0, seed, "noise12") - dry
                for db in (12, 18, 24, 30, 36, 42, 48, 54, None):
                    gain = 0 if db is None else 10**((12-db)/20)
                    y = dry + gain*noise
                    frame = y[RATE//2-480:RATE//2+480]
                    measured = pitch(frame)
                    for method, found in methods(lpc(frame), measured):
                        r = dict(grid="noise_sweep", f0=f0, measured_f0=measured, speed=1.,
                                 **measure(found, truth, 1., f0))
                        cells.setdefault((db, method), []).append(r)
    return [dict(db=db, method=method, **summarize(items)) for (db, method), items in cells.items()]


def local_snr_36():
    """Explain the sweep using whole-second power in fixed +/-150 Hz bands."""
    result = {}
    for name, truth in SHAPES.items():
        snr = []
        for f0 in (80, 150, 250):
            for seed in range(12110, 12118):
                y = synth(truth, BW, f0, seed)
                n = (synth(truth, BW, f0, seed, "noise12") - y) * 10**(-24/20)
                clean, noise = np.abs(np.fft.rfft([y, n]))**2
                snr.append([10*np.log10(clean[f-150:f+151].sum()/noise[f-150:f+151].sum())
                            for f in truth])
        result[name] = np.median(snr, axis=0).tolist()
    return result


def write_csv(path, items):
    with path.open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(items[0]))
        writer.writeheader()
        writer.writerows(items)


def main():
    data = list(trials())
    tables = groups(data)
    DEST.mkdir(parents=True, exist_ok=True)
    write_csv(DEST / "trials.csv", data)
    write_csv(DEST / "groups.csv", tables)
    report = dict(
        reference="Fitch et al. (2025) Fig. 2, conceptual comparison only. "
                  "https://doi.org/10.1186/s12915-025-02188-w",
        rate=RATE, orders=ORDERS, windows_ms=WINDOWS, preemphasis=PRE, shapes=SHAPES,
        bandwidths=BW, stress_shapes=STRESS, stress_bandwidths=WIDE, speeds=SPEEDS,
        source="Stationary random-phase harmonics, 1/k amplitude. Stress uses one locked "
               "phase and 1/k^1.25. Broadband uses a random-phase tilted spectrum. "
               "Eight paired seeds except stress, which has one per shape and pitch.",
        method="LPC autocorrelation, Hann window, lowest four roots in 100-5000 Hz with "
               "1-600 Hz bandwidth. Report requires four eligible pairs. Stable requires "
               "orders 8 and 14 within max(50 Hz, 5%) of order 10. Low pitch requires "
               "autocorrelation F0 <= 40% of estimated F1. Both requires both.",
        interpretation="Precision is all FOUR within max(50 Hz, 5%) of playback-shifted "
                       "digital poles among complete reports. Correct fraction includes "
                       "misses in denominator. For no_poles each returned set is spurious. "
                       "Attraction counts poles >50 Hz from any positive source harmonic "
                       "estimated within 25 Hz of one among complete reports.",
        proxy="Inverse slope against half-odd index. Spacing error compares to playback "
              "truth. Original bias compares to pre-playback truth. This is a scale "
              "diagnostic only. Perfect recovery still shifts the inverse proxy by "
              "+11.11% at 0.90x and -9.09% at 1.10x. Paired speed shifts are the "
              "10th, median and 90th percentiles vs clean on common 80 ms reports.",
        transfer_checks=transfer_checks(), paired_speed=paired_speed(data),
        noise_design="Post-hoc 80 ms low-pitch sweep, fresh seeds 12110-12117. "
                     "Same whole-signal white noise realization scaled to each SNR "
                     "after filtering. Null dB indicates the paired clean source. "
                     "At 36 dB overall, report median SNR within +/-150 Hz of each "
                     "pole for the whole second before pre-emphasis.",
        noise_sweep=noise_sweep(), local_snr_36=local_snr_36(),
        limits="Digital pole frequencies can differ from transfer-function maxima. "
               "Stationary, linear, known four-pair simulation. No real recordings, "
               "no acoustic attribution or body-size inference. Conditions reuse seeds. "
               "Stress tests change multiple factors and are descriptive.",
        pooled=[r for r in tables if r["shape"] == "all" and r["f0"] == "all"])
    (DEST / "summary.json").write_text(json.dumps(report, allow_nan=False, indent=2) + "\n",
                                       encoding="utf8")
    for r in report["pooled"]:
        if r["window_ms"] == 80 and r["condition"] == "clean":
            print(r["grid"], r["method"], r["correct"], "correct of", r["reported"],
                  "reported on", r["n"])


if __name__ == "__main__":
    main()
