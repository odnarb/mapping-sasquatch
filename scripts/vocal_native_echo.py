"""Short same-track repeats within 100 to 820 ms, by native stereo channel.

Run with OPENBLAS_NUM_THREADS=1 and python -B scripts/vocal_native_echo.py.
Screen 100 ms windows on a 20 ms hop for the strongest later waveform.
Refine over native samples, then map consecutive 10 ms bins. This covers
the self-match exclusion gap of cross-track probes. A periodic tone can
produce close matches too. Inspect the temporal extent and broadband fit
before censoring. No edit direction, mechanism, or speaker is inferred.
"""
import argparse
import csv
import json
import re

import numpy as np

from vocal_native_check import native, OUT, SR, STEP
from vocal_native_dense import DEC, features, coarse_signal, local_peak

DEST = OUT/"native_check"/"self"
HOP = SR//50
BIN = SR//100
FIRST = STEP
LAST = 41*HOP
NEIGHBOR = 100


def candidates(x):
    """One possible positive or inverted match per query, inclusive delays."""
    if len(x) < 2*STEP:
        return
    z = coarse_signal(x)
    n = STEP//DEC
    frames = np.lib.stride_tricks.sliding_window_view(z, n)[:(len(x)-STEP)//DEC+1]
    first, last, hop = FIRST//DEC, LAST//DEC, HOP//DEC
    starts = np.arange(0, len(frames)-first, hop)
    for t in range(0, len(starts), 32):
        a = starts[t:t+32]
        base = int(a[0])+first
        refs = frames[base:int(a[-1])+last+1]
        sim = features(frames[a]) @ features(refs).T
        lag = base+np.arange(len(refs))[None, :]-a[:, None]
        score = np.where((lag >= first) & (lag <= last), abs(sim), -1.)
        for i, j in enumerate(score.argmax(axis=1)):
            if score[i, j] >= .65:
                yield int(a[i])*DEC, int(lag[i, j])*DEC


def correlation(a, b):
    x = a.astype(float)
    y = b.astype(float)
    x -= x.mean(-1, keepdims=True)
    y -= y.mean(-1, keepdims=True)
    aa, bb = (x*x).sum(-1), (y*y).sum(-1)
    valid = np.minimum(aa, bb) >= x.shape[-1]*1e-9
    return np.where(valid, (x*y).sum(-1)/np.maximum(1e-30, np.sqrt(aa*bb)), 0.)


def verify(x, pos, coarse):
    """Best absolute peak within 100 samples. No between-channel lag lock."""
    left = max(pos+FIRST, pos+coarse-NEIGHBOR)
    right = min(len(x), pos+STEP+LAST, pos+coarse+STEP+NEIGHBOR)
    a = x[pos:pos+STEP]
    i = local_peak(a, x[left:right])
    if i is None:
        return None
    b = x[left+i:left+i+STEP]
    r = float(correlation(a, b))
    d = float(correlation(np.diff(a), np.diff(b)))
    sign = 1 if r >= 0 else -1
    if sign*r >= .95 and sign*d >= .80:
        return dict(lag_samples=left+i-pos, polarity=sign, raw=r, diff=d,
                    query_start_s=pos/SR)
    return None


def intervals(x, lag, sign):
    """Map qualifying 10 ms bins at a fixed lag. Retain runs of at least 50 ms."""
    if not FIRST <= lag <= LAST or sign not in (-1, 1):
        raise ValueError("Unsupported lag or polarity")
    n = max(0, (len(x)-lag)//BIN)
    good = []
    for i in range(0, n, 1000):
        a, b = i*BIN, min(i+1000, n)*BIN
        u = x[a:b].reshape(-1, BIN)
        v = x[a+lag:b+lag].reshape(-1, BIN)
        raw = sign*correlation(u, v)
        diff = sign*correlation(np.diff(u), np.diff(v))
        good.extend((np.flatnonzero((raw >= .95) & (diff >= .80))+i).tolist())
    result = []
    for run in np.split(good, np.flatnonzero(np.diff(good) > 1)+1):
        if len(run) < 5:
            continue
        i, j = int(run[0])*BIN, int(run[-1]+1)*BIN
        a, b = x[i:j], x[i+lag:j+lag]
        result.append(dict(query_start_s=i/SR, query_end_s=j/SR,
                           reference_start_sample=i+lag, reference_end_sample=j+lag,
                           raw=float(correlation(a,b)),
                           diff=float(correlation(np.diff(a),np.diff(b))),
                           sd_ratio=float(np.std(b.astype(float))/np.std(a.astype(float)))))
    return result


def search(data):
    hits, found, counts = [], [], []
    for ch, x in enumerate(data.T):
        count = 0
        for pos, lag in candidates(x):
            count += 1
            result = verify(x, pos, lag)
            if result:
                hits.append(dict(channel=ch, **result))
        counts.append(count)
        delays = {(p["lag_samples"], p["polarity"]) for p in hits if p["channel"] == ch}
        for lag, sign in sorted(delays):
            spans = intervals(x, lag, sign)
            if spans:
                found.append(dict(channel=ch, lag_samples=lag, polarity=sign, intervals=spans))
    return dict(candidates=counts, probes=hits, offsets=found)


def run(names):
    with (OUT/"inventory.csv").open(encoding="utf-8-sig") as f:
        inventory = {r["id"]: r for r in csv.DictReader(f)}
    DEST.mkdir(parents=True, exist_ok=True)
    for name in names:
        if name not in inventory or not re.fullmatch("[a-zA-Z0-9_]+", name):
            raise ValueError("Unexpected track ID")
        data = native(inventory[name])
        result = search(data)
        result.update(query=name, reference=name, sr=SR,
                      source_hashes={name: inventory[name]["sha256"]},
                      limits="Single-channel evidence. Periodic signals and repetition "
                             "can agree. Review candidate supports before excluding.")
        (DEST/f"{name}.json").write_text(
            json.dumps(result, allow_nan=False, indent=2)+"\n", encoding="utf8")
        print(name, result["candidates"], len(result["probes"]),
              "fits", len(result["offsets"]), "supported offsets", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--tracks", nargs="+", default=["v2_09_mp3", "v2_05_mp3"])
    run(p.parse_args().tracks)
