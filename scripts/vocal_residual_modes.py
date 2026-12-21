"""Explore dependence of the best scaled residual pair on smooth changes.

Run after vocal_reuse_index.py and vocal_native_echo.py with
OPENBLAS_NUM_THREADS=1 and python -B scripts/vocal_residual_modes.py.
Split features along time or frequency by an orthogonal cosine projection.
Rank the full scaled winner under the projected part and the remainder,
with each part independently rescaled. A low rank under slow change alone
can reflect an energy transition, production processing, or sound onset.
This is an exploratory pair ranking on the same recordings.
"""
import hashlib
import json

import numpy as np

from vocal_field_order import A, B, HALF, INDEX, features
from vocal_native_echo import DEST as SELF
from vocal_residual_audit import argmin, rescale
from vocal_reuse_index import native_spans, intersects
from vocal_phrase import distances
from vocal_scan import OUT, SR
from vocal_short_replays import read_csv, load_audio

DEST = OUT/"residual_modes.json"
MODES = (1, 2, 4, 8)


def smooth(x, axis, k):
    """First k nonconstant orthonormal DCT-II basis functions."""
    if x.ndim != 3 or axis not in (1, 2) or not 0 < k < x.shape[axis]:
        raise ValueError("Need [batch,time,bands], a non-batch axis, and valid k")
    n = x.shape[axis]
    phi = (np.arange(n)[:, None]+.5)*np.arange(1, k+1)[None, :]
    basis = np.sqrt(2/n)*np.cos(np.pi*phi/n)
    a = np.moveaxis(x, axis, -1)
    return np.moveaxis((a@basis)@basis.T, -1, axis)


def audit(x, y, query, anchor, counts=MODES):
    def unit(z):
        return rescale(z, "window")

    def pair(ij):
        i, j = ij
        return [query[i], anchor[j]]

    x, y = unit(x), unit(y)
    d = distances(x, y)
    index = argmin(d)

    def ranking(cost):
        return dict(rank=int(np.sum(cost <= cost[index]+1e-9)), winner=pair(argmin(cost)))

    direct = np.sum((x[:, None]-y[None, :])**2, axis=(2, 3))/x.shape[1]
    tests = []
    for axis, name in ((1, "time"), (2, "frequency")):
        for k in counts:
            a, b = smooth(x, axis, k), smooth(y, axis, k)
            projected = distances(unit(a), unit(b))
            remainder = distances(unit(x-a), unit(y-b))
            fractions = [float(np.mean(a[index[0]]**2)), float(np.mean(b[index[1]]**2))]
            tests.append(dict(axis=name, modes=k, winner_power_fraction=fractions,
                              projected=ranking(projected), remainder=ranking(remainder)))
    return dict(pair_count=int(d.size), scaled_winner=pair(index), direct=ranking(direct),
                tests=tests)


def masks(index, rows):
    strict, filtered, hashes = {}, {}, {}
    for name in (A, B):
        centers = index["tracks"][name]["strict"]["centers"]
        strict[name] = centers
        path = SELF/f"{name}.json"
        content = path.read_bytes()
        hashes[name] = hashlib.sha256(content).hexdigest()
        same = json.loads(content)
        if (same["query"] != name or same["reference"] != name or
                same["source_hashes"][name] != rows[name]["sha256"] or
                index["hashes"][name] != rows[name]["sha256"]):
            raise ValueError("Stale masks")
        exclusions = [span for _, span, _ in native_spans(same)]
        filtered[name] = [t for t in centers if not intersects(t-.4, t+.4, exclusions)]
    return {"strict": strict, "no_short_self": filtered}, hashes


def run():
    raw = INDEX.read_bytes()
    rows = {r["id"]: r for r in read_csv(OUT/"inventory.csv")}
    plans, hashes = masks(json.loads(raw), rows)
    result = []
    for alternate in (False, True):
        waves = {k: load_audio(rows[k], int(rows[k]["selected_channel"]) ^ int(alternate))
                 for k in (A, B)}
        for name, plan in plans.items():
            residuals = {}
            for k in (A, B):
                points = [round(t*SR) for t in plan[k]]
                if not points or min(points) < HALF or max(points)+HALF > len(waves[k]):
                    raise ValueError("Missing or stale centers")
                clips = np.stack([waves[k][p-HALF:p+HALF] for p in points])
                residuals[k] = features(clips)["residual"]
            r = audit(residuals[A], residuals[B], plan[A], plan[B])
            print(name, alternate, r["pair_count"], r["scaled_winner"],
                  [(t["projected"]["rank"],t["remainder"]["rank"]) for t in r["tests"]],
                  flush=True)
            result.append(dict(mask=name, alternate=alternate, **r))
    report = dict(index_sha256=hashlib.sha256(raw).hexdigest(), self_sha256=hashes,
                  results=result,
                  limits="Rank among pairs, not among time orders. Multiple exploratory "
                         "representations, overlapping windows and dependent channel views.")
    DEST.write_text(json.dumps(report, allow_nan=False, indent=2)+"\n", encoding="utf8")


if __name__ == "__main__":
    run()
