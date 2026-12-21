"""Dense search for short constant-delay reuse in native stereo recordings.

Run with OPENBLAS_NUM_THREADS=4 and python -B scripts/vocal_native_dense.py
from the checkout. No previous probe selections or replay masks are inputs.
Coarse first-channel waveform search across reference tiles every 9 samples.
Both channels must then agree on a native integer lag using the center
100 ms. Validate adjacent halves and both raw and differenced waveforms.
Finally veto periodic aliases by refitting 200 ms over a wider neighborhood.
Channel agreement is a consistency check on one recording, not replication.
All diagnostics remain private. Does not test time-warped copies.
"""
import argparse
import csv
import json
import re
import time

import numpy as np

from vocal_native_check import native, scan, stereo, OUT, SR, STEP

DEST = OUT/"native_check"/"dense"
DEC = 9
TAP = 7
FRAME = 2*STEP//DEC
TILE = 8192
FLOOR = .70
WIDE = 100


def coarse_signal(y):
    """Low-pass near 1200 Hz, then difference to reduce hum dominance."""
    if y.ndim != 1 or len(y) < 2*STEP or not np.isfinite(y).all():
        raise ValueError("Need at least 200 ms of finite mono audio")
    k = np.arange(-120, 121)
    h = np.sinc(2400*k/SR)*np.hanning(len(k))
    a = np.convolve(y, np.asarray(h/h.sum(), np.float32), "same")[::DEC]
    # Preserve the clock origin while suppressing artificially loud edges.
    return np.diff(a, prepend=a[0])


def features(frames):
    """Uniform sample subset of each frame for distance screening only."""
    x = np.array(frames[:, ::TAP], dtype=np.float32, order="C", copy=True)
    x -= x.mean(axis=1, keepdims=True)
    scale = np.linalg.norm(x, axis=1, keepdims=True)
    x /= np.where(scale > 1e-5, scale, np.inf)
    return x


def proposals(x, y, tile=TILE):
    """Best absolute match per 200 ms query and reference tile.

    All complete 100 ms query-grid steps. Reference frames straddle tile
    boundaries. Inputs are native PCM first channels.
    """
    if tile < 1:
        raise ValueError("Invalid tile length")
    window = np.lib.stride_tricks.sliding_window_view
    queries = window(coarse_signal(x), FRAME)[::STEP//DEC]
    queries = queries[:(len(x)-2*STEP)//STEP+1]
    refs = window(coarse_signal(y), FRAME)[:(len(y)-2*STEP)//DEC+1]
    a = features(queries)
    for i in range(0, len(refs), tile):
        b = features(refs[i:i+tile])
        sim = a @ b.T
        np.abs(sim, out=sim)
        j = sim.argmax(axis=1)
        score = sim[np.arange(len(j)), j]
        for k in np.flatnonzero(score >= FLOOR):
            yield (int(k)*STEP+STEP, (i+int(j[k]))*DEC+STEP, float(score[k]))


def local_peak(x, y):
    """Native sample index within a short padded reference, or None."""
    n = len(x)
    if not 2 <= n <= len(y):
        raise ValueError("Invalid peak window lengths")
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    x = x - x.mean()
    energy = x @ x
    c = np.r_[0., y.cumsum()]
    v = np.r_[0., (y*y).cumsum()]
    ss = v[n:]-v[:-n] - (c[n:]-c[:-n])**2/n
    if energy <= n*1e-9 or np.max(ss) <= n*1e-9:
        return None
    dot = np.correlate(y, x, mode="valid")
    score = np.abs(dot)/np.sqrt(np.where(ss > n*1e-9, ss, np.inf))
    return int(np.argmax(score))


def verify(x, y, p, q):
    """Refit central 100 ms. Require the same native delay on both channels."""
    half = STEP//2
    if p < STEP or p+STEP > len(x) or q < STEP or q+STEP > len(y):
        return None
    a = x[p-half:p+half]
    b = y[q-half-DEC:q+half+DEC]
    indices = [local_peak(a[:, c], b[:, c]) for c in (0, 1)]
    if None in indices or indices[0] != indices[1]:
        return None
    q += indices[0]-DEC
    if q < STEP or q+STEP > len(y):
        return None
    a = x[p-STEP:p+STEP]
    b = y[q-STEP:q+STEP]
    raw = stereo(a, b)
    sign = 1 if raw[0] >= 0 else -1
    if min(sign*raw) < .90:
        return None
    diff = stereo(np.diff(a, axis=0), np.diff(b, axis=0))
    if min(sign*diff) < .80:
        return None
    a, b = a.reshape(2, STEP, 2), b.reshape(2, STEP, 2)
    halves = stereo(a, b)
    dh = stereo(np.diff(a, axis=1), np.diff(b, axis=1))
    if np.min(sign*halves) < .70 or np.min(sign*dh) < .55:
        return None
    return dict(center_s=p/SR, lag_samples=q-p, polarity=sign,
                raw=raw.tolist(), diff=diff.tolist(),
                halves=halves.tolist(), diff_halves=dh.tolist())


def nearby_lags(x, y, p, lag):
    """Competing peaks within 100 samples, including adjacent cycles."""
    left = max(0, p+lag-STEP-WIDE)
    right = min(len(y), p+lag+STEP+WIDE)
    a, b = x[p-STEP:p+STEP], y[left:right]
    indices = [local_peak(a[:, c], b[:, c]) for c in (0, 1)]
    return [None if i is None else left+i+STEP-p for i in indices]


def search(x, y):
    """Return accepted anchors and their support at fixed integer lags."""
    hits = []
    unstable = []
    candidates = 0
    for p, q, score in proposals(x[:, 0], y[:, 0]):
        candidates += 1
        hit = verify(x, y, p, q)
        if hit:
            lag = hit["lag_samples"]
            peaks = nearby_lags(x, y, p, lag)
            if peaks == [lag, lag]:
                hits.append(dict(hit, coarse=score))
            else:
                unstable.append(dict(hit, coarse=score, nearby_lags=peaks))
    delays = {(r["lag_samples"], r["polarity"]) for r in hits}
    offsets = [dict(lag_samples=lag, polarity=sign, intervals=scan(x, y, lag, sign))
               for lag, sign in sorted(delays)]
    return dict(probe_count=(len(x)-2*STEP)//STEP+1,
                candidates=candidates, probes=hits, unstable=unstable, offsets=offsets)


def run(query, references):
    with (OUT/"inventory.csv").open(encoding="utf-8-sig") as f:
        inventory = {r["id"]: r for r in csv.DictReader(f)}
    for key in [query]+references:
        if key not in inventory or not re.fullmatch("[a-zA-Z0-9_]+", key):
            raise ValueError("Unexpected track ID")
    if query in references:
        raise ValueError("Cannot cross-validate a track against itself")
    x = native(inventory[query])
    DEST.mkdir(parents=True, exist_ok=True)
    for reference in references:
        start = time.monotonic()
        report = search(x, native(inventory[reference]))
        report.update(query=query, reference=reference, sr=SR,
                      source_hashes={k: inventory[k]["sha256"] for k in (query, reference)},
                      limits="First-channel screen, 200 ms probes every 100 ms. "
                             "Two-channel confirmation uses the same recording. "
                             "Fixed-lag 100 ms grid coverage does not establish edit "
                             "boundaries, cause, direction, or exhaustive detection.")
        path = DEST/f"{query}__{reference}.json"
        path.write_text(json.dumps(report, allow_nan=False, indent=2)+"\n", encoding="utf8")
        print(query, reference, report["candidates"], "candidates", len(report["probes"]),
              "hits", len(report["offsets"]), "lags", round(time.monotonic()-start, 2),
              "seconds", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--query", default="v2_09_mp3")
    parser.add_argument("--references", nargs="+",
                        default=["v2_01_mp3", "v2_03_mp3", "v2_04_mp3"])
    args = parser.parse_args()
    run(args.query, args.references)
