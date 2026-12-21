"""Test a rejection threshold on a disjoint take of each spoken digit.

Use the same FSDD release and manifest fields as vocal_digits.py. Put #0
and #9 in fsdd, #1 and #10 in fsdd_holdout. Both folders must be private.
Run with --lock (development only), then --evaluate. Freeze artifacts before
evaluating. Set OPENBLAS_NUM_THREADS=1. No audio or listener data is exported.

The ten classes and speakers are reused across the two sets. The held-out
speaker in each fold is excluded from its calibration and all galleries.
Multiple omissions, noise draws and clips are nested within six speakers.
Synthetic degradation is applied to probes only. Interpreting trials as
independent population observations would give spurious precision.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import wave

import numpy as np

import vocal_digits
import vocal_phrase
from vocal_digits import BASE, SR, noisy, representation, set_cost
from vocal_scan import OUT

DEST = OUT/"open_set"
LOCK = DEST/"development.json"
CAL = ("clean", "white12")
STRESS = ("clean","white12","white0","pink12","room6","room0","fast","slow")
SEED = 929145
REPEATS = 32
METHODS = ("duration","mean","spectrum","residual","unit","unit_reverse","unit_unordered")


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def version():
    return {Path(path).name:digest(path) for path in
            (__file__,vocal_digits.__file__,vocal_phrase.__file__)}


def data(base, probe, gallery):
    table, hashes = {}, set()
    with (base/"provenance.csv").open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            d, i = int(row["digit"]), int(row["index"])
            if i not in (probe,gallery):
                continue
            k = (i,row["speaker"],d)
            p = (base/row["relative_path"]).resolve()
            p.relative_to(base.resolve())
            if k in table or d not in range(10) or digest(p) != row["sha256"]:
                raise ValueError("Duplicate or corrupt manifest entry")
            if row["split"] != ("train" if i == gallery else "test"):
                raise ValueError("Wrong split")
            with wave.open(str(p),"rb") as w:
                if (w.getframerate(),w.getnchannels(),w.getsampwidth()) != (SR,1,2):
                    raise ValueError("Invalid recording format")
                raw = w.readframes(w.getnframes())
            hashes.add(hashlib.sha256(raw).hexdigest())
            table[k] = np.frombuffer(raw, "<i2").astype(float)/32768
    voices = sorted({s for i,s,d in table})
    if len(voices)!=6 or len(hashes)!=120 or len(table)!=120:
        raise ValueError("Expected 120 distinct recordings")
    return voices, sorted(hashes), [[table[i,s,d] for s in voices for d in range(10)]
                                     for i in (probe,gallery)]


def degrade(y, name, seed):
    rng = np.random.default_rng(seed)
    if name == "clean":
        return y.copy()
    if name in ("slow","fast"):
        rate = .90 if name == "slow" else 1.10
        # Pre-filter before linear re-sampling for both rate conditions.
        z = np.fft.rfft(y)
        z[np.fft.rfftfreq(len(y),1/SR)>3500] = 0
        return np.interp(np.arange(0,len(y),rate),np.arange(len(y)),np.fft.irfft(z,len(y)))
    if name.startswith("white"):
        return noisy(y, int(name[5:]), rng)
    if name not in ("pink12","room6","room0"):
        raise ValueError("Unknown condition")
    x = y-y.mean()
    if name.startswith("room"):
        # Preserve file lengths and avoid copying boundary samples into the end.
        for _ in range(4):
            lag = int(rng.integers(48,720))
            x[lag:] += rng.uniform(-.35,.45)*y[:-lag]
    db = int(name[4:])
    f = np.fft.rfftfreq(len(y),1/SR)
    mask = np.maximum(80,f)**(-.5)
    z = np.fft.irfft(np.fft.rfft(rng.normal(size=len(y)))*mask,len(y))
    z -= z.mean()
    return x+z*np.linalg.norm(x)/np.linalg.norm(z)*10**(-db/20)


def matrix(inputs, gallery, raw, shape, condition, test, rep):
    noisy_inputs = [degrade(x, condition, [SEED, int(test), STRESS.index(condition),rep,j])
                    for j,x in enumerate(inputs)]
    features = np.stack([representation(x) for x in noisy_inputs])
    x, residual, unit = features.transpose(1,0,2,3)
    length = np.log([len(y) for y in noisy_inputs])
    duration = abs(length[:,None]-np.log([len(y) for y in gallery]))
    mean = x.mean(1)[:,None,:]-raw.mean(1)[None,:,:]
    return dict(duration=duration, mean=(mean**2).sum(-1),
                spectrum=vocal_phrase.distances(x,raw),
                residual=vocal_phrase.distances(residual,raw-raw.mean(1,keepdims=True)),
                unit=vocal_phrase.distances(unit,shape),
                unit_reverse=vocal_phrase.distances(unit[:,::-1],shape),
                unit_unordered=set_cost(unit,shape))


def fold(d, speaker, exclude):
    """Median across exactly four templates per class."""
    if speaker == exclude or not 0 <= speaker < 6 or not 0 <= exclude < 6:
        raise ValueError("Need disjoint speaker and omission")
    if d.shape != (60,60) or not np.isfinite(d).all():
        raise ValueError("Invalid costs")
    refs = [i for i in range(6) if i not in (speaker,exclude)]
    z = d.reshape(6,10,6,10)[speaker]
    return np.median(z[:,refs,:],axis=1)


def cutoff(scores):
    """Strict < at test. At most floor(.05*n) development false accepts."""
    z = np.sort(np.ravel(scores))
    if len(z)<20 or not np.isfinite(z).all():
        raise ValueError("Too few or invalid negatives")
    return float(z[len(z)//20])


def negatives(z):
    return z[~np.eye(10,dtype=bool)].reshape(10,9)


def calibrate(d):
    thresholds = []
    for held in range(6):
        n = np.vstack([negatives(fold(d,i,held)) for i in range(6) if i!=held])
        thresholds.append({"candidate":cutoff(n), "search":cutoff(n.min(1))})
    return thresholds


def metrics(z, t):
    """Absent gallery drops truth. Present gallery omits one distractor at a time."""
    neg = negatives(z)
    hit = z.diagonal()[:,None]
    omit = np.eye(9,dtype=bool)
    rival = np.where(omit[None,:,:],np.inf,neg[:,None,:]).min(2)
    best = hit < rival-1e-10
    accepted = np.minimum(hit,rival)<t
    return np.array([(neg.min(1)<t).mean(), (neg<t).mean(), best.mean(),
                     (accepted & best).mean(), (accepted & ~best).mean(), (~accepted).mean()])


KEYS = ("absent_false","candidate_false","present_rank1","correct_accept","wrong_accept","reject")


def score(d, thresholds):
    rows = []
    for s in range(6):
        outcomes = [metrics(fold(d,s,omit),thresholds[s])
                    for omit in range(6) if omit!=s]
        rows.append(np.mean(outcomes,0))
    return np.array(rows)


def preparation(inputs):
    features = np.stack([representation(y) for y in inputs])
    return features[:,0], features[:,2]


def freeze():
    voices, hashes, (x,a) = data(BASE,0,9)
    raw, unit = preparation(a)
    cuts = {}
    for c in CAL:
        values = matrix(x,a,raw,unit,c,False,0)
        cuts[c] = {k:calibrate(d) for k,d in values.items()}
    lock = dict(version=version(), voices=voices, hashes=hashes, thresholds=cuts,
                primary="white12 -> white12 unit search vs spectrum search, macro by speaker",
                limit="Reused speakers and labels. Different recordings in development and test.")
    DEST.mkdir(exist_ok=True,parents=True)
    if LOCK.exists():
        if lock != json.loads(LOCK.read_text()):
            raise ValueError("Existing lock differs")
    else:
        with LOCK.open("x") as f:
            json.dump(lock,f,indent=2,allow_nan=False)
    print("Development lock", digest(LOCK))


def evaluate():
    lock = json.loads(LOCK.read_text())
    if lock["version"] != version():
        raise ValueError("Code changed after calibration")
    voices, hashes, (x,a) = data(BASE.parent/"fsdd_holdout",1,10)
    if voices != lock["voices"] or set(hashes).intersection(lock["hashes"]):
        raise ValueError("Voice order changed or PCM leakage")
    raw, unit = preparation(a)
    for condition in STRESS:
        n = 1 if condition in ("clean","fast","slow") else REPEATS
        dest = DEST/(condition+".json")
        if dest.exists():
            saved = json.loads(dest.read_text())
            if saved["lock"] != digest(LOCK) or saved["hashes"] != hashes:
                raise ValueError("Stale test results")
            continue
        runs = []
        for rep in range(n):
            d = matrix(x,a,raw,unit,condition,True,rep)
            runs.append(np.array([[[score(d[m],[v[k] for v in lock["thresholds"][cal][m]])
                                     for m in METHODS] for k in ("search","candidate")] for cal in CAL]))
        avg = np.mean(runs,axis=0)
        report = dict(lock=digest(LOCK), hashes=hashes, condition=condition, replicates=n,
                      speakers=voices, axis_order=["calibration","rule","method","speaker","metric"],
                      calibration=CAL, rule=["search","candidate"], method=METHODS, metrics=KEYS,
                      scores=avg.tolist(), values_by_draw=np.array(runs).mean(axis=4).tolist())
        with dest.open("x") as f:
            json.dump(report,f,allow_nan=False)
        v = avg[1,0].mean(1)
        print(condition,n, "white12-search [absent FA, correct accept]",
              {m:row[[0,3]].round(3).tolist() for m,row in zip(METHODS,v)},flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--lock",action="store_true")
    action.add_argument("--evaluate",action="store_true")
    args = parser.parse_args()
    freeze() if args.lock else evaluate()
