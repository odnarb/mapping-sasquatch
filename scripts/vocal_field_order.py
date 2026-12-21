"""Descriptive order sensitivity across field tracks. Never infer p from rank.

Run after vocal_reuse_index.py on a CUDA-equipped system. All 576 queries
against all anchors are recomputed per order. The center 160 ms are fixed.
Overlap, temporal smoothness and shared recording characteristics can shift
ranks. Channels and windows do not constitute independent observations.
"""
import hashlib
import json

import numpy as np

from vocal_cuda_dtw import permutation_scores
from vocal_order_bias import orders, rank_search
from vocal_phrase import FRAME, WIDTH, mel_filters
from vocal_reuse_index import DEST as INDEX
from vocal_scan import SR, OUT
from vocal_short_replays import read_csv, load_audio

DEST = OUT/"field_order.json"
HALF = WIDTH*FRAME//2
A, B = "v2_05_mp3", "v2_09_mp3"


def features(clips):
    if clips.ndim != 2 or clips.shape[1] != WIDTH*FRAME or not np.isfinite(clips).all():
        raise ValueError("Expected finite 800 ms windows")
    frames = clips.astype(float).reshape(len(clips), WIDTH, FRAME)
    power = abs(np.fft.rfft(frames*np.hanning(FRAME)))**2
    def log(x, axis):
        z = np.log(np.maximum(x, np.maximum(1e-20, x.max((1,2), keepdims=True)*1e-6)))
        return z-z.mean(axis=axis, keepdims=True)
    spectrum = log(power @ mel_filters().T, 2)
    energy = log((frames**2).mean(2, keepdims=True), 1)
    return dict(spectrum=spectrum, residual=spectrum-spectrum.mean(1, keepdims=True),
                energy=energy)


def locations(audio, tracks, names, mask, packed):
    key = "packed" if packed else "centers"
    labels, waves = [], []
    for name in names:
        for t in tracks[name][mask][key]:
            p = round(t*SR)
            if p < HALF or p+HALF > len(audio[name]):
                raise ValueError("Stale time outside waveform")
            labels.append((name,t))
            waves.append(audio[name][p-HALF:p+HALF])
    return labels, features(np.stack(waves))


def greedy(cost, q, a, limit=3):
    """Select disjoint examples within each side for illustration."""
    d = cost.copy()
    best = []
    while len(best) < limit and np.isfinite(d).any():
        i,j = np.unravel_index(d.argmin(), d.shape)
        best.append(dict(query=q[i], anchor=a[j], value=float(d[i,j])))
        for x, idx, matrix in ((q, i, d), (a, j, d.T)):
            for k,(name,t) in enumerate(x):
                if name == x[idx][0] and abs(t-x[idx][1]) < .8-1e-7:
                    matrix[k,:] = np.inf
    return best


def summary(d, q, a):
    # The last order is a full reversal, outside of the 576 block orders.
    ranks = rank_search(d[:-1])
    best = greedy(d[0], q, a)
    baseline = d[:-1].min((1,2))
    return dict(best_rank=ranks[0], median_nearest_rank=ranks[1],
                best=best, reverse_best=float(d[-1].min()),
                identity_median_nearest=float(np.median(d[0].min(0))),
                median_best=float(np.median(baseline)),
                relative_improvement=1-float(baseline[0])/max(1e-15,float(np.median(baseline))))


def run():
    index = json.loads(INDEX.read_text())
    tracks = index["tracks"]
    fields = [k for k in tracks if k.startswith("field_")]
    if len(fields) != 1:
        raise ValueError("This study expects one non-album field track")
    plans = [("within", [A], [B]), ("across", [A,B], fields)]
    inventory = {r["id"]: r for r in read_csv(OUT/"inventory.csv")}
    perm = np.vstack([orders(), np.arange(WIDTH-1,-1,-1,dtype=np.int32)])
    rows = []
    for alt in (False, True):
        audio = {}
        for name in [A,B]+fields:
            r = inventory[name]
            if r["sha256"] != index["hashes"][name]:
                raise ValueError("Stale exclusion list")
            ch = int(r["selected_channel"]) ^ int(alt and int(r["channels"]) == 2)
            audio[name] = load_audio(r, ch)
        for mask, packed in [("canonical",False), ("strict",False), ("strict",True)]:
            for comparison, qnames, anames in plans:
                q, x = locations(audio, tracks, qnames, mask, packed)
                a, y = locations(audio, tracks, anames, mask, packed)
                mean_diff = x["spectrum"].mean(1)[:,None,:]-y["spectrum"].mean(1)[None,:,:]
                static = greedy((mean_diff**2).sum(2), q, a)
                results = {}
                for key in x:
                    d = permutation_scores(x[key], y[key], perm)
                    results[key] = summary(d,q,a)
                rows.append(dict(comparison=comparison, alternate=alt, mask=mask, packed=packed,
                                 queries=len(q), anchors=len(a), static=static, methods=results))
                print(comparison, alt, mask, packed, len(q), len(a),
                      [(v["best_rank"],v["median_nearest_rank"]) for v in results.values()], flush=True)
    obj = dict(index_sha256=hashlib.sha256(INDEX.read_bytes()).hexdigest(), order_count=len(perm)-1,
               interpretation="Descriptive ranks only, not valid permutation p-values.", results=rows)
    DEST.write_text(json.dumps(obj, indent=2, allow_nan=False)+"\n")
    return obj


if __name__ == "__main__":
    run()
