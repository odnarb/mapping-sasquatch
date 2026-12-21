"""A paired degradation check for 1:2:4 harmonic detections on human voices.

python scripts/vocal_stack_noise.py after vocal_segments.py --controls.
Supply the local word list, story clips and modern readings. Adds white noise
in memory. Broadband whole-clip SNR includes pauses. This is a sensitivity
test, not a noise model of any field recording or a test for two voices.
"""
import hashlib

import numpy as np

from vocal_segments import DEST, csv_out, decode, external, rows, stack_check


def add_noise(y, noise, db):
    if y.shape != noise.shape or y.ndim != 1 or not np.isfinite(db):
        raise ValueError("Need equal-length mono vectors and finite SNR")
    ref = np.linalg.norm(y.astype(float))
    scale = np.linalg.norm(noise)
    if not np.isfinite(ref + scale) or min(ref, scale) <= 0:
        raise ValueError("Need non-silent finite signal and noise")
    return (y + noise*(ref / scale * 10**(-db / 20))).astype(np.float32)


def run():
    baseline = {r["id"]: r for r in rows(DEST/"stacks.csv")}
    results = []
    for key, path in external():
        if key.startswith("rate"):  # exclude synthetic English
            continue
        y = decode(path)
        seed = int(hashlib.sha256(key.encode()).hexdigest()[:8], 16)
        noise = np.random.default_rng(seed).standard_normal(len(y))
        for db in (None, 12, 0):
            check = stack_check(key, y if db is None else add_noise(y, noise, db))
            if db is None and any(str(check[k]) != baseline[key][k] for k in ("frames", "stacked", "periodic")):
                raise ValueError("Stale baseline for "+key)
            results.append(dict(snr_db=db, seed=seed, **check))
    if not results:
        raise ValueError("No private controls found")
    csv_out(DEST/"stack_noise.csv", results)
    for level in (None, 12, 0):
        group = [r for r in results if r["snr_db"] == level]
        total = sum(r["frames"] for r in group)
        hits = sum(r["stacked"] for r in group)
        print(level, len(group), hits, total, round(100*hits/total, 3))


if __name__ == "__main__":
    run()
