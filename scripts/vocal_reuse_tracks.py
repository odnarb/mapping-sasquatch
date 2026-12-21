"""Extend spectrotemporal searches along a source clock and check the waveform.

Run after vocal_dense_reuse.py. Treat strong paths as sensitivity exclusions.
All correlations are descriptive. The spectral and waveform checks use the
same recordings. Local peak fitting and overlapping windows inflate scores.
"""
from functools import lru_cache
import json

import numpy as np

from vocal_dense_reuse import DEST as DENSE
from vocal_scan import SR, OUT
from vocal_short_replays import load_audio, read_csv

DEST = OUT/"reuse_tracks"
QUALITY = .75
GAP = .3


def fit(hits):
    a = np.array([p["center"] for p in hits])
    b = np.array([p["reference_center"] for p in hits])
    rate, start = np.polyfit(a, b, 1)
    errors = (b-start-rate*a)*1000
    return dict(first=float(a[0]), last=float(a[-1]), n=len(hits),
                rate=float(rate), offset_s=float(start), max_ms=float(abs(errors).max()),
                median_r=float(np.median([p["r"] for p in hits])))


def lines(hits, min_count=6):
    """Allow up to two missed steps. Restrict offset change across each step."""
    ordered = sorted((p for p in hits if p["r"] >= QUALITY), key=lambda p: p["center"])
    if min_count < 2:
        raise ValueError("At least two observations are needed")
    runs = []
    for p in ordered:
        if runs:
            last = runs[-1][-1]
            dt = p["center"]-last["center"]
            dr = p["reference_center"]-last["reference_center"]
            if 0 < dt <= GAP+1e-6 and abs(dr-dt) <= .012+.025*dt:
                runs[-1].append(p)
                continue
        runs.append([p])
    for run in runs:
        if len(run) < min_count:
            continue
        result = fit(run)
        if .975 <= result["rate"] <= 1.025 and result["max_ms"] < 25:
            yield result


def best_corr(x, y):
    """Normalized correlation and zero-based best start. Reject silent frames."""
    if len(x) > len(y):
        raise ValueError("Search region shorter than query")
    x, y = np.asarray(x, float), np.asarray(y, float)
    x = x-x.mean()
    n = len(x)
    cs = np.cumsum(np.r_[0., y])
    sq = np.cumsum(np.r_[0., y*y])
    yy = (sq[n:]-sq[:-n])-(cs[n:]-cs[:-n])**2/n
    xx = np.dot(x, x)
    c = np.where(np.minimum(xx, yy) > n*1e-9,
                 np.correlate(y, x)/np.sqrt(np.maximum(1e-25, xx*yy)), 0.)
    i = np.argmax(abs(c))
    return float(c[i]), int(i)


def check(x, y, line):
    """Non-overlapping 100 ms blocks. Test nearby references at ±1 and ±2 s too.

    Only location is fitted within +/-30 ms for each block. The speed is
    frozen for the entire spectral path. Keep all off-target matches even
    when the same passage may be playing around the shifted time.
    """
    rate = line["rate"]
    half = SR//20
    margin = round(.03*SR)
    t = np.arange(-half, half)
    lo = round((line["first"]-.4)*10)
    hi = round((line["last"]+.4)*10)
    rows = []
    for i in range(lo, hi):
        center = (i+.5)/10
        p = round(center*SR)
        q = round((center*rate+line["offset_s"])*SR)
        if p-half < 0 or p+half > len(x):
            continue
        probe = np.interp(t/rate, t, x[p-half:p+half])
        row = dict(start_s=i/10, shifts={})
        for shift in (0, 1, -1, 2, -2):
            target = q+shift*SR
            if target < half+margin or target+half+margin > len(y):
                continue
            value, index = best_corr(probe, y[target-half-margin:target+half+margin])
            if shift:
                row["shifts"][str(shift)] = round(value, 6)
            else:
                row.update(raw_r=round(value, 6), lag_samples=index-margin)
        if "raw_r" in row:
            rows.append(row)
    return rows


def describe(rows):
    raw = [abs(r["raw_r"]) for r in rows]
    shifts = [abs(s) for r in rows for s in r["shifts"].values()]
    n = len(raw)
    good = sum(v >= .60 for v in raw)
    strong = n >= 10 and good >= .60*n
    med = float(np.median(raw)) if raw else None
    off = float(np.median(shifts)) if shifts else None
    return dict(n=n, qualifying=good, median_abs=med, off_n=len(shifts),
                off_qualifying=sum(v >= .60 for v in shifts), off_median_abs=off,
                supported=bool(strong and off is not None and med-off >= .25))


def run():
    inventory = {r["id"]: r for r in read_csv(OUT/"inventory.csv")}

    @lru_cache(maxsize=3)
    def audio(key):
        r = inventory[key]
        return load_audio(r, int(r["selected_channel"]))

    DEST.mkdir(parents=True, exist_ok=True)
    paths = sorted(DENSE.glob("*_0__*_primary.json"))
    if not paths:
        raise FileNotFoundError("Run the dense search first")
    for path in paths:
        obj = json.loads(path.read_text())
        a, b = obj["query"], obj["reference"]
        if (obj["source_sha256"], obj["sha256"]) != (inventory[a]["sha256"], inventory[b]["sha256"]):
            raise ValueError("Input hash mismatch")
        found = []
        for line in lines(obj["hits"]):
            rows = check(audio(a), audio(b), line)
            found.append(dict(**line, summary=describe(rows), waveform=rows))
        report = dict(query=a, reference=b, source_sha256=obj["source_sha256"],
                      sha256=obj["sha256"], scanned=obj["scanned"], paths=found)
        (DEST/path.name).write_text(json.dumps(report, indent=2, allow_nan=False)+"\n")
        if found:
            print(a, b, len(found), sum(v["summary"]["supported"] for v in found), flush=True)


if __name__ == "__main__":
    run()
