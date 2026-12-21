"""Natural, isolated-digit controls for fixed DTW and variance normalization.

Use Free Spoken Digit Dataset, 26eb9aaf76e81b692f806f9140c2d2777410d7a1,
https://github.com/Jakobovski/free-spoken-digit-dataset (CC BY-SA 4.0).
Private inputs: controls/fsdd/provenance.csv with relative_path, sha256,
digit, speaker, index, split. Use #0 test, #9 template for 6 x 10 cells.
The same sixty trimmed test clips are reused across all stress conditions.
No fitted classifier, tuning, augmentation of the gallery or field labels.
"""
import csv
import hashlib
import json
import wave

import numpy as np

from vocal_scan import ROOT, OUT
from vocal_phrase import distances, WIDTH

BASE = ROOT/"controls"/"fsdd"
DEST = OUT/"digits.json"
SR, FRAME, STEP = 8000, 200, 40
SEED = 934224


def inventory(base):
    cells = {}
    with (base/"provenance.csv").open(encoding="utf-8-sig", newline="") as stream:
        for r in csv.DictReader(stream):
            idx, digit = int(r["index"]), int(r["digit"])
            if idx not in (0,9):
                continue
            if r["split"] != ("train" if idx == 9 else "test") or digit not in range(10):
                raise ValueError("Split or label mismatch")
            key = (idx, r["speaker"], digit)
            path = (base/r["relative_path"]).resolve()
            path.relative_to(base.resolve())
            if key in cells or hashlib.sha256(path.read_bytes()).hexdigest() != r["sha256"]:
                raise ValueError("Duplicate or modified cell")
            with wave.open(str(path), "rb") as f:
                if (f.getframerate(),f.getnchannels(),f.getsampwidth()) != (SR,1,2):
                    raise ValueError("Expected mono PCM16 at 8 kHz")
                data = f.readframes(f.getnframes())
            cells[key] = np.frombuffer(data, "<i2").astype(float)/32768
    speakers = sorted({s for i,s,d in cells})
    if len(speakers) != 6 or len(cells) != 120:
        raise ValueError("Need six speakers with both splits")
    if len({hashlib.sha256(x.tobytes()).digest() for x in cells.values()}) != len(cells):
        raise ValueError("Duplicated PCM")
    return speakers, [[cells[i,s,d] for s in speakers for d in range(10)] for i in (0,9)]


def representation(y):
    if len(y) < FRAME+STEP or np.std(y) < 1e-8 or not np.isfinite(y).all():
        raise ValueError("Degenerate input")
    # Keep only the original file extent. Resample feature time, never audio pitch.
    frames = np.lib.stride_tricks.sliding_window_view(y, FRAME)[::STEP]
    freq = np.fft.rfftfreq(FRAME, 1/SR)
    edges = np.geomspace(800, 4500, 26)-700
    a,b,c = (edges[k:k+24,None] for k in range(3))
    filters = np.maximum(0, np.minimum((freq-a)/(b-a), (c-freq)/(c-b)))
    sub = abs(np.fft.rfft(frames*np.hanning(FRAME)))**2 @ filters.T
    log = np.log(np.maximum(sub, sub.max()*1e-6))
    log -= log.mean(1, keepdims=True)
    t = np.linspace(0, len(log)-1, WIDTH)
    z = np.stack([np.interp(t, np.arange(len(col)), col) for col in log.T],axis=1)
    residual = z-z.mean(0)
    scale = np.sqrt(np.mean(residual**2))
    return z, residual, residual/max(1e-10,scale)


def noisy(x, db, rng):
    noise = rng.standard_normal(len(x))
    signal = x-np.mean(x)
    return signal+noise*np.linalg.norm(signal)/np.linalg.norm(noise)*10**(-db/20)


def set_cost(q, a):
    """Symmetric nearest-frame baseline with order discarded."""
    d = ((q*q).sum(-1)[:,None,:,None]+(a*a).sum(-1)[None,:,None,:]
         -2*q[:,None]@a.transpose(0,2,1)[None])
    return .5*(d.min(-1).mean(-1)+d.min(-2).mean(-1))


def costs(inputs, templates):
    q, a = [np.stack([representation(y) for y in data]) for data in (inputs, templates)]
    length = np.log([len(y) for y in inputs])
    target = np.log([len(y) for y in templates])
    mean = q[:,0].mean(1)[:,None,:]-a[:,0].mean(1)[None,:,:]
    result = dict(duration=abs(length[:,None]-target), mean=(mean**2).sum(-1))
    for i,key in enumerate(("spectrum","residual","unit")):
        xx, yy = q[:,i], a[:,i]
        result[key] = distances(xx,yy)
        result[key+"_reverse"] = distances(xx[:,::-1],yy)
        result[key+"_set"] = set_cost(xx,yy)
        result[key+"_norm_only"] = (xx**2).sum((1,2))[:,None]+(yy**2).sum((1,2))[None]
    return result


def evaluate(d, same=False):
    """One nearest class by median distance across other voices. Count ties as failures."""
    if d.shape != (60,60) or not np.isfinite(d).all():
        raise ValueError("Need finite 60 by 60 costs")
    rows = []
    for i in range(6):
        block = d[i*10:(i+1)*10].reshape(10,6,10)
        scores = block[:,i] if same else np.median(block[:,np.arange(6)!=i],axis=1)
        ranks = np.sum(scores <= (scores.diagonal()[:,None]+1e-8), axis=1)
        rows.append(ranks)
    all_ranks = np.array(rows)
    return dict(correct=int((all_ranks==1).sum()), per_speaker=(all_ranks==1).sum(1).tolist(),
                ranks=all_ranks.tolist(), mean_rank=float(all_ranks.mean()))


def run():
    speakers, (test, train) = inventory(BASE)
    report = dict(speakers=speakers, seed=SEED, split="0 probe, 9 gallery",
                  limit="Fixed subset and repeated noise draws. Six speakers, sixty probes.", scores={})
    for db in (None, 12, 0):
        rng = np.random.default_rng(SEED)
        inputs = [noisy(y,db,rng) for y in test] if db is not None else test
        values = costs(inputs,train)
        scores = {key:dict(other=evaluate(d), same=evaluate(d,True)) for key,d in values.items()}
        report["scores"][str(db)] = scores
        print(db,"cross/same", " ".join(f"{k} {v['other']['correct']}/{v['same']['correct']}"
                                        for k,v in scores.items()),flush=True)
    DEST.write_text(json.dumps(report, indent=2, allow_nan=False)+"\n")
    return report


if __name__ == "__main__":
    run()
