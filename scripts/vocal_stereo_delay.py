"""Hold out samples when testing changing delay between published channels.

Per second use five 100 ms slices to select a delay and gain at 16 kHz,
then score the other five. Reverse roles. Also train a fixed delay, a
delay per 10 seconds and a delay per half. Center each 100 ms slice;
trim edges so the interpolation never samples the opposite fold.
Positive lag means right later. Signed fit permits inverted recordings.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np
from vocal_scan import SR, ROOT, OUT, decode

UNIT = SR//10
LAGS = np.arange(-20, 21)
NAMES = ("fixed", "halves", "ten_seconds", "per_second")


def moments(lr):
    if len(lr) < 2*SR or lr.ndim != 2 or lr.shape[-1] != 2 or not np.isfinite(lr).all():
        raise ValueError("Need two seconds of finite stereo audio")
    trim = int(max(abs(LAGS)))
    count = len(lr)//SR
    a = lr[:count*SR].reshape(-1, 2, UNIT, 2)
    out = np.zeros((len(a), 2, len(LAGS), 3))
    for begin in range(0, len(a), 64):
        piece = a[begin:begin+64].astype(float)
        left = piece[:, :, trim:-trim, 0]
        left -= left.mean(axis=-1, keepdims=True)
        right = piece[:, :, :, 1]
        width = UNIT-2*trim
        # This computes exactly the same 41 dot products as a lag scan.
        for k, (l, r) in enumerate(zip(left.reshape(-1,width), right.reshape(-1, UNIT))):
            dest = out[begin+k//2,k%2]
            dest[:,0] = l @ l
            partial = np.r_[0., r.cumsum()]
            energy = np.r_[0., (r*r).cumsum()]
            dest[:,1] = np.maximum(0, energy[width:]-energy[:-width] -
                                    (partial[width:]-partial[:-width])**2/width)
            dest[:,2] = np.correlate(r,l,mode="valid")
    return out.reshape(count,5,2,len(LAGS),3).sum(axis=1)


def fit(stats):
    xx, yy, xy = np.moveaxis(stats,-1,0)
    cov = xy / np.sqrt(np.maximum(xx*yy,1e-24))
    index = np.argmax(abs(cov),axis=-1)
    index = np.where(np.max(abs(cov),axis=-1)>1e-6,index,len(LAGS)//2)
    ix = np.arange(len(index)), index
    return index, xy[ix]/np.maximum(xx[ix],1e-12)


def evaluate(stats, labels):
    _, inverse = np.unique(labels, return_inverse=True)
    sufficient = np.zeros((inverse.max()+1,)+stats.shape[1:])
    np.add.at(sufficient, inverse, stats)
    risks, truth, rho, lag, gains = [], [], [], [], []
    for fold in (0,1):
        idx, gain = fit(sufficient[:,fold])
        idx, gain = idx[inverse], gain[inverse]
        xx, yy, xy = stats[np.arange(len(stats)),1-fold,idx].T
        truth.append(yy)
        risks.append(yy + gain*gain*xx - 2*gain*xy)
        rho.append(xy/np.sqrt(np.maximum(xx*yy, 1e-24)))
        lag.append(LAGS[idx])
        gains.append(gain)
    base = np.sum(truth,axis=0)
    good = base > 1e-6
    if not good.any():
        return None, []
    relative = 1-np.sum(risks,axis=0)/np.maximum(base,1e-12)
    result = dict(energy_gain=float(1-np.sum(risks)/base.sum()),
                  median_gain=float(np.median(relative[good])),
                  valid_seconds=int(sum(good)), median_abs_r=float(np.median(np.abs(rho)[:,good])),
                  within_sample=int(((abs(lag[0]-lag[1]) <= 1) & good).sum()))
    details = [dict(start_s=int(s), fit_lags=[int(row[s]) for row in lag],
                    gain=[round(float(row[s]),6) for row in gains],
                    test_r=[round(float(row[s]),6) for row in rho],
                    reduction=round(float(relative[s]),6)) for s in np.flatnonzero(good)]
    return result, details


def profile(lr):
    stats = moments(lr)
    t = np.arange(len(stats))
    result = {}
    for tag, group in zip(NAMES,(t*0, (t >= len(t)//2), t//10, t)):
        result[tag], details = evaluate(stats,group)
    result["samples"] = details
    return result


def run():
    with (OUT/"inventory.csv").open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    outputs = {}
    for row in rows:
        if int(row["channels"]) != 2:
            continue
        path = (ROOT/row["path"]).resolve()
        path.relative_to(ROOT.resolve())
        if hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
            raise ValueError("Check inventory")
        x = np.stack([decode(path, k) for k in range(2)], axis=1)
        obj = profile(x)
        obj["sha256"] = row["sha256"]
        outputs[row["id"]] = obj
        print(row["id"], [round(obj[tag]["energy_gain"],4) if obj[tag] else None for tag in NAMES], flush=True)
    return {"sr": SR, "positive": "right later", "test_direction": "L to R", "tracks": outputs}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUT/"stereo_delay.json")
    args = parser.parse_args()
    results = run()
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(results, indent=2, allow_nan=False)+"\n",encoding="utf-8")
