"""Synthetic timing controls for event detectors. All labels are envelope centers.

The voiced stimuli contain no words. Measuring detection on sweeps and knocks
separately illustrates how well a detector can respond to nonlinguistic events.
"""

import numpy as np


SR = 16_000
_COUNT = 12


def _train(kind, interval_s, seed=1741):
    """Keep the same event shapes and relative jitter at all three tempos."""
    rng = np.random.default_rng(seed)
    gaps = interval_s * rng.uniform(.93, 1.07, _COUNT - 1)
    centers = np.rint(SR * (.35 + np.r_[0., gaps.cumsum()])).astype(int)
    y = np.zeros(centers[-1] + round(.35 * SR))
    half = round(SR * {"voiced": .120, "sweep": .085, "knock": .018}[kind])
    t = np.arange(-half, half + 1) / SR
    envelope = np.hanning(t.size)
    for j, center in enumerate(centers):
        if kind == "voiced":
            # A harmonic source weighted by three broad resonances. The
            # 240 ms windows overlap at the medium and fast tempos.
            f0 = rng.uniform(105, 225)
            freq = np.arange(f0, 4800, f0)
            peaks = [(680, 1220, 2510), (330, 2180, 2930), (420, 880, 2270)]
            weights = sum(np.exp(-.5 * ((freq - f) / bw) ** 2)
                          for f, bw in zip(peaks[j % 3], (95, 135, 200)))
            phase = rng.uniform(-np.pi, np.pi, len(freq))
            source = np.sin(2 * np.pi * np.outer(t, freq) + phase)
            wave = (source * ((weights + .04) / np.sqrt(freq))).sum(axis=1)
        elif kind == "sweep":
            slope = (-1) ** j * 7000
            wave = np.sin(2 * np.pi * (1600 * t + .5 * slope * t**2))
        else:
            wave = rng.standard_normal(len(t)) + np.cos(2 * np.pi * 880 * t)
        wave *= envelope
        wave *= rng.uniform(.45, 1.) / np.sqrt(np.mean(wave**2))
        y[center - half:center + half + 1] += wave
    return y, centers / SR


def fixtures():
    """Yield (condition, mono audio at SR, center times in seconds).

    SNR uses whole-clip RMS, including the leading and trailing margins.
    Each tempo shares one dry signal and one noise realization across levels.
    """
    for i, (tempo, interval) in enumerate((("slow", .32), ("medium", .20), ("fast", .125))):
        dry, centers = _train("voiced", interval)
        noise = np.random.default_rng(276 + i).standard_normal(dry.size)
        noise *= np.linalg.norm(dry) / np.linalg.norm(noise)
        gain = .9 / (np.max(np.abs(dry)) + np.max(np.abs(noise)) * 10**(-6 / 20))
        for level, db in (("clean", np.inf), ("18db", 18), ("6db", 6)):
            y = gain * (dry + noise * 10**(-db / 20))
            yield f"voiced_{tempo}_{level}", y, centers.copy()

    for kind in ("sweep", "knock"):
        y, centers = _train(kind, .20)
        yield f"nonspeech_{kind}", .9 * y / np.max(np.abs(y)), centers

    yield "none_silence", np.zeros(SR * 4), np.empty(0)
    noise = np.random.default_rng(495).standard_normal(SR * 4)
    yield "none_white_noise", .5 * noise / np.max(np.abs(noise)), np.empty(0)


def challenge():
    """Fresh jitter, pitch, phase, level and noise, same synthesis family.

    20 paired trials per tempo, whole-clip 12 dB SNR. Seeds do not overlap
    the development fixtures. This cannot predict natural speech accuracy.
    """
    for seed in range(4200, 4220):
        for interval in (.110, .140, .170):
            y, expected = _train("voiced", interval, seed)
            noise = np.random.default_rng(seed + 1000).standard_normal(len(y))
            y += noise * np.linalg.norm(y) / np.linalg.norm(noise) * 10**(-12 / 20)
            yield f"jitter_{round(1000*interval)}_{seed}", .9*y/np.max(abs(y)), expected


def _times(values):
    x = np.asarray(values, dtype=float)
    if x.ndim != 1 or not np.isfinite(x).all() or (x < 0).any():
        raise ValueError("Expected a vector of finite nonnegative times in seconds")
    return np.sort(x).tolist()


def score(centers_s, detected_s, tolerance_s=.05):
    """Maximize one-to-one matches within ±tolerance, then minimize total error.

    The dynamic program uses sorted times because uncrossing two matches
    preserves feasibility and cannot increase total absolute error. This is
    intended for the short fixtures. Undefined ratios are returned as None.
    """
    if not np.isfinite(tolerance_s) or tolerance_s < 0:
        raise ValueError("Expected a finite nonnegative tolerance")
    truth, detections = _times(centers_s), _times(detected_s)
    n, m = len(truth), len(detections)
    # Each state stores (number of matches, negative total error).
    best = [[(0, 0.)] * (m + 1) for _ in range(n + 1)]
    for i, a in enumerate(truth, 1):
        for j, b in enumerate(detections, 1):
            best[i][j] = max(best[i - 1][j], best[i][j - 1])
            delta = abs(a - b)
            if delta <= tolerance_s + 1e-12:  # Inclusive decimal boundary.
                hits, cost = best[i - 1][j - 1]
                best[i][j] = max(best[i][j], (hits + 1, cost - delta))
    pairs = []
    i, j = n, m
    while i and j:
        if best[i][j] == best[i - 1][j]:
            i -= 1
        elif best[i][j] == best[i][j - 1]:
            j -= 1
        else:
            pairs.append([truth[i - 1], detections[j - 1]])
            i -= 1
            j -= 1
    pairs.reverse()
    tp = len(pairs)
    errors = [abs(a - b) * 1000 for a, b in pairs]
    return dict(tp=tp, fp=m - tp, fn=n - tp,
                precision=tp / m if m else None, recall=tp / n if n else None,
                f1=2 * tp / (n + m) if n + m else None,
                median_abs_error_ms=float(np.median(errors)) if tp else None,
                matches=pairs)
