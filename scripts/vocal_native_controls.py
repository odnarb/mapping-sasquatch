"""Stress-test stable dense replay anchors and the complete discovery search.

Run with OPENBLAS_NUM_THREADS=4 and python -B scripts/vocal_native_controls.py
after vocal_native_dense.py. Phase rotations preserve individual spectra and
the stereo cross-spectrum. Circular tests condition on selected anchors.
The full-search null uses one surrogate per query, rotated in 200 ms blocks.
Block edges may change local features. Neither counts independent trials
nor estimates a calibrated false discovery rate. No audio is saved.
"""
import argparse
import csv
import json
import re

import numpy as np

from vocal_native_check import native, OUT, SR, STEP, stereo
from vocal_native_dense import DEST, search

SEED = 20261221
DRAWS = 8
N = STEP*2


def phases(rng, draws, n):
    z = np.exp(2j*np.pi*rng.random((draws, n//2+1)))
    z[:, 0] = 1
    if n % 2 == 0:
        z[:, -1] = rng.choice([-1, 1], size=draws)
    return z


def rotated(x, rng):
    """Share random rotations across stereo channels within each block."""
    out = np.empty_like(x, dtype=float)
    for i in range(0, len(x), N):
        block = x[i:i+N].astype(float)
        z = phases(rng, 1, len(block))[0]
        spec = np.fft.rfft(block, axis=0)
        out[i:i+N] = np.fft.irfft(spec*z[:, None], n=len(block), axis=0)
    return out


def circular_passes(a, b, rng, draws=DRAWS):
    """Count draws admitting some common signed raw and first-difference lag.

    Evaluate every circular shift. The derivative is circular too. No
    half-window or local-peak veto is used, making this a permissive screen.
    """
    if a.shape != (N, 2) or b.shape != (N, 2):
        raise ValueError("Expected 200 ms stereo windows")
    a, b = a.astype(float), b.astype(float)
    a -= a.mean(0)
    b -= b.mean(0)
    z = phases(rng, draws, N)
    if min(a.std(0).min(), b.std(0).min()) <= np.sqrt(1e-9):
        return 0
    h = np.fft.rfft(a, axis=0).conj()*np.fft.rfft(b, axis=0)
    spectrum = h / np.sqrt((a*a).sum(0)*(b*b).sum(0))
    first = np.fft.irfft(z*spectrum[:, 0], axis=1)
    selected = np.max(np.abs(first), axis=1) >= .90
    if not selected.any():
        return 0
    z, first = z[selected], first[selected]
    second = np.fft.irfft(z*spectrum[:, 1], axis=1)
    sign = np.sign(first)
    raw = np.minimum(abs(first), sign*second)
    # A circular backward difference acts on both waveforms.
    w = 2-2*np.cos(2*np.pi*np.arange(N//2+1)/N)
    aa, bb = a-np.roll(a, 1, axis=0), b-np.roll(b, 1, axis=0)
    if min(aa.std(0).min(), bb.std(0).min()) <= np.sqrt(1e-9):
        return 0
    diff = (h*w[:, None])/np.sqrt((aa*aa).sum(0)*(bb*bb).sum(0))
    d = np.fft.irfft(z[:, :, None]*diff, axis=1)
    joint = (raw >= .90) & (np.min(d*sign[:, :, None], axis=2) >= .80)
    return int(joint.any(axis=1).sum())


def fixed_controls(x, y, hits):
    rng = np.random.default_rng(SEED)
    shifted, neighbors, passed = [], [], 0
    for p in hits:
        i = round(SR*p["center_s"])
        j = i+p["lag_samples"]
        a, b = x[i-STEP:i+STEP], y[j-STEP:j+STEP]
        for k in (j-SR, j+SR):
            if STEP <= k <= len(y)-STEP:
                shifted.append(stereo(a, y[k-STEP:k+STEP]))
        for off in (-N, N):
            h, k = i+off, j+off
            if STEP <= h <= len(x)-STEP and STEP <= k <= len(y)-STEP:
                neighbors.append(p["polarity"]*stereo(x[h-STEP:h+STEP], y[k-STEP:k+STEP]))
        passed += circular_passes(a, b, rng)
    return dict(anchors=len(hits), shifted=len(shifted),
                max_shifted_abs_r=float(np.max(np.abs(shifted))) if shifted else None,
                neighbors=len(neighbors),
                neighbors_both_above_90=sum(int(min(r) > .9) for r in neighbors),
                circular_draws=len(hits)*DRAWS, circular_passes=passed)


def run(query, references):
    with (OUT/"inventory.csv").open(encoding="utf-8-sig") as f:
        inventory = {r["id"]: r for r in csv.DictReader(f)}
    for key in [query]+references:
        if key not in inventory or not re.fullmatch("[a-zA-Z0-9_]+", key):
            raise ValueError("Unexpected track ID")
    x = native(inventory[query])
    null = rotated(x, np.random.default_rng(SEED)).astype(x.dtype)
    destination = DEST/"controls"
    destination.mkdir(parents=True, exist_ok=True)
    for reference in references:
        filename = f"{query}__{reference}.json"
        dense = json.loads((DEST/filename).read_text(encoding="utf8"))
        hashes = {k: inventory[k]["sha256"] for k in (query, reference)}
        if ("unstable" not in dense or dense["source_hashes"] != hashes or
                dense["query"] != query or dense["reference"] != reference):
            raise ValueError("Rerun the dense search with these recordings first")
        y = native(inventory[reference])
        fixed = fixed_controls(x, y, dense["probes"])
        print(query, reference, fixed, flush=True)
        block = search(null, y)
        report = dict(query=query, reference=reference, sr=SR, source_hashes=hashes,
                      seed=SEED, fixed=fixed, block_phase_search=block,
                      limits="Descriptive stress tests only. Overlapping anchors, "
                             "one full-search block-phase surrogate per query, "
                             "possible discontinuities at 200 ms block boundaries.")
        (destination/filename).write_text(
            json.dumps(report, allow_nan=False, indent=2)+"\n", encoding="utf8")
        print(query, reference, "block-rotated candidates", block["candidates"],
              "accepted", len(block["probes"]), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--query", default="v2_09_mp3")
    parser.add_argument("--references", nargs="+",
                        default=["v2_01_mp3", "v2_03_mp3", "v2_04_mp3"])
    args = parser.parse_args()
    run(args.query, args.references)
