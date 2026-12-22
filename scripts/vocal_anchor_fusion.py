"""Prospective detector fusion on new L2-ARCTIC speakers and prompts.

Run in order with the original private controls from vocal_phone_anchors.py
and the same-format L2-ARCTIC provenance.csv from vocal_reviewed_anchors.py:
    python -B scripts/vocal_anchor_fusion.py develop
    python -B scripts/vocal_anchor_fusion.py predict
    python -B scripts/vocal_anchor_fusion.py score

The new controls in phone_anchors/l2_holdout use the 12 previously unused
speakers, and the first six common reviewed prompt IDs after a0010.
Guanlong Zhao et al., L2-ARCTIC, Interspeech 2018, CC BY-NC 4.0.
https://doi.org/10.21437/Interspeech.2018-1110
https://psi.engr.tamu.edu/l2-arctic-corpus-docs/
Retain all source notices. No text or audio is released by this program.
A timing match is only agreement with a vowel interval midpoint.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np

import vocal_phone_anchors as a
import vocal_reviewed_anchors as r

HOLDOUT = a.BASE/"l2_holdout"
OUT = a.DEST.parent/"fusion"
VOICES = ("YBAA","ZHAA","NCC","TXHC","RRBI","TNI","YDCK","YKWK","ERMS","NJS","THV","TLV")
TEXTS = tuple(f"arctic_a{i:04d}" for i in (11,13,18,19,20,21))
SEED = 454320
RIDGE = .03
MODELS = ("combined","support","no_acf")
NAMES = (*a.METHODS,*MODELS)


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,allow_nan=False).encode()).hexdigest()


def source():
    scripts = ("vocal_anchor_fusion","vocal_phone_anchors","vocal_reviewed_anchors",
               "vocal_segments","vocal_segment_controls","vocal_phrase_bench")
    return digest([(Path(__file__).parent/(s+".py")).read_text(encoding="utf8") for s in scripts])


def write_once(name, data):
    OUT.mkdir(parents=True,exist_ok=True)
    content = json.dumps(data,indent=2,allow_nan=False)+"\n"
    path = OUT/name
    if path.exists() and path.read_text(encoding="utf8") != content:
        raise ValueError("Preserve the existing run before starting a different experiment")
    path.write_text(content,encoding="utf8")


def periodicity(x):
    """Maximum normalized correlation over 32..224 samples in a 40 ms frame."""
    x = x-x.mean()
    if len(x) != 640:
        raise ValueError("Expected 40 ms at 16 kHz")
    lags = np.arange(32,225)
    c = np.correlate(x,x,"full")[len(x)-1+lags]
    power = np.r_[0.,np.cumsum(x*x)]
    norm = np.sqrt(np.maximum(0.,power[len(x)-lags]*(power[-1]-power[lags])))
    return float(np.clip(np.max(c/np.maximum(norm,1.e-12)),0.,1.))


def features(x):
    """Candidate union only. No target, language, voice, condition or count cues."""
    events = a.detect(x)
    t = np.unique([v for times in events.values() for v in times])
    if not len(t):
        return events,t,np.empty((0,22))
    votes = []
    for tol in (0.,.03):
        for m in a.METHODS:
            near = abs(t[:,None]-np.asarray(events[m])[None,:]) <= tol+1e-12
            votes.append(near.any(1).astype(float))
    shifts = np.array([-1280,0,1280])
    midpoint = np.rint(t*a.SR).astype(int)
    index = midpoint[:,None,None]+shifts[None,:,None]+np.arange(-320,320)+1600
    windows = np.pad(x,1600)[index]
    signal = windows[:,1]
    level = np.log((windows**2).mean(-1)+1.e-12)
    local = level[:,1]-np.log((x*x).mean()+1.e-12)
    delta = level[:,1,None]-level[:,[0,2]]
    spec = abs(np.fft.rfft((signal-signal.mean(1,keepdims=True))*np.hanning(640)))**2
    hz = np.fft.rfftfreq(640,1/a.SR)
    edges = (80,300,800,2000,4000,7500)
    bands = np.column_stack([spec[:,(hz>=lo)&(hz<hi)].sum(1)
                             for lo,hi in zip(edges,edges[1:])])
    relative = np.log((bands+1.e-12)/(bands.sum(1,keepdims=True)+5.e-12))
    flat = np.log(spec+1.e-12).mean(1)-np.log(spec.mean(1)+1.e-12)
    acf = np.array([[periodicity(frame) for frame in group] for group in windows])
    z = np.column_stack((*votes,local,delta,delta.min(-1),relative,flat,
                         acf[:,1],acf[:,1]-acf[:,0],acf[:,1]-acf[:,2],
                         acf[:,1]*np.maximum(0.,local)))
    if not np.isfinite(z).all():
        raise ValueError("Nonfinite candidate features")
    return events,t,z


def select(x, model):
    if model == "support":
        return x[:,:8]
    if model == "no_acf":
        return x[:,:-4]
    if model != "combined":
        raise ValueError("Unknown model")
    return x


def train(trials, name):
    x = select(np.vstack([z for _,z,_ in trials]), name)
    y = np.concatenate([(abs(t[:,None]-centers[None,:])<=a.TOLERANCE+1e-12).any(1)
                        for t,_,centers in trials]).astype(float)
    scale = np.maximum(x.std(0),1.e-8)
    u = (x-x.mean(0))/scale
    penalty = np.eye(x.shape[1])*len(y)*RIDGE
    beta = np.linalg.solve(u.T@u+penalty,u.T@(y-y.mean()))/scale
    return dict(name=name,coefficients=beta.tolist(),intercept=float(y.mean()-x.mean(0)@beta))


def suppress(t, values):
    """Greedy descending confidence, then earlier time, 80 ms minimum gap."""
    picked = []
    for i in np.argsort(-values,kind="stable"):
        if all(abs(t[i]-time) >= .08-1.e-12 for time in picked):
            picked.append(float(t[i]))
            yield float(values[i]),float(t[i])


def ranking(t,z,model):
    x = select(z,model["name"])
    values = x@np.asarray(model["coefficients"])+model["intercept"]
    if not np.isfinite(values).all():
        raise ValueError("Nonfinite scores")
    return suppress(t,values)


def cutoff(trials,model):
    """Maximize pooled F1 on training recordings only. Higher cutoff wins ties."""
    changes = []
    hits = 0
    for t,z,centers in trials:
        chosen = []
        last = 0
        for value,time in ranking(t,z,model):
            chosen.append(time)
            count = a.matches(centers,sorted(chosen))
            changes.append((value,count-last))
            last = count
    if not changes:
        raise ValueError("No candidates")
    changes.sort(reverse=True)
    ntruth = sum(len(c) for _,_,c in trials)
    best = -1.
    for j,(value,increment) in enumerate(changes):
        hits += increment
        if j+1<len(changes) and changes[j+1][0] == value:
            continue
        f1 = 2*hits/(ntruth+j+1)
        if f1 > best:
            best,threshold = f1,value
    return dict(cutoff=threshold,training_f1=best)


def develop():
    cells = a.inventory()
    trials = []
    for i,k in enumerate(sorted(cells)):
        for condition in a.CONDITIONS:
            _,t,z = features(a.scenario(cells[k]["x"],condition,SEED+i))
            trials.append((t,z,cells[k]["centers"]))
    models = {}
    for name in MODELS:
        model = train(trials,name)
        models[name] = dict(**model,**cutoff(trials,model))
    result = dict(source=source(),models=models,seed=SEED,penalty=RIDGE,
                  training_sha256=hashlib.sha256((a.BASE/"provenance.csv").read_bytes()).hexdigest(),
                  clips=len(cells),primary="pooled 50 ms combined versus default energy")
    result["lock"] = digest(result)
    write_once("lock.json",result)
    return result


def load_lock():
    lock = json.loads((OUT/"lock.json").read_text(encoding="utf8"))
    signature = lock.pop("lock")
    if signature != digest(lock) or lock["source"] != source():
        raise ValueError("Code or calibration changed before transfer")
    lock["lock"] = signature
    return lock


def inventory():
    rows = {}
    with (HOLDOUT/"provenance.csv").open(encoding="utf-8-sig",newline="") as stream:
        for item in csv.DictReader(stream):
            k = item["speaker"]+"/"+item["utterance"]
            if k in rows or item["license"] != "CC BY-NC 4.0":
                raise ValueError("Unexpected test source")
            rows[k] = item
    if set(rows) != {s+"/"+t for s in VOICES for t in TEXTS}:
        raise ValueError("Need all 72 predeclared tests")
    known = []
    for base in (a.BASE,r.BASE):
        with (base/"provenance.csv").open(encoding="utf-8-sig",newline="") as stream:
            known.extend(csv.DictReader(stream))
    for name in ("pcm_sha256","prompt_sha256","speaker"):
        if {x[name] for x in known} & {x[name] for x in rows.values()}:
            raise ValueError("Holdout overlap")
    if len({x["pcm_sha256"] for x in rows.values()}) != len(rows):
        raise ValueError("Repeated waveform")
    return rows


def verified(row,path,hash_key):
    f = (HOLDOUT/row[path]).resolve()
    f.relative_to(HOLDOUT.resolve())
    if hashlib.sha256(f.read_bytes()).hexdigest() != row[hash_key]:
        raise ValueError("Changed fixture")
    return f


def predict():
    """Seal all predictions before opening any holdout annotation content."""
    lock = load_lock()
    rows = inventory()
    found = {c:{} for c in a.CONDITIONS}
    for i,k in enumerate(sorted(rows)):
        x = r.decode(verified(rows[k],"relative_path","sha256")).astype(float)
        for c in a.CONDITIONS:
            events,t,z = features(a.scenario(x,c,SEED+i+10000))
            for name,model in lock["models"].items():
                events[name] = sorted(time for value,time in ranking(t,z,model)
                                      if value >= model["cutoff"])
            found[c][k] = events
    result = dict(lock=lock["lock"],inventory=digest(rows),detections=found)
    result["seal"] = digest(result)
    write_once("predictions.json",result)
    return result["seal"]


def evaluate():
    lock = load_lock()
    found = json.loads((OUT/"predictions.json").read_text(encoding="utf8"))
    seal = found.pop("seal")
    rows = inventory()
    if (found["lock"]!=lock["lock"] or digest(rows)!=found["inventory"]
            or digest(found)!=seal):
        raise ValueError("Test fixture or predictions changed")
    targets = {k:r.tier(verified(v,"label_path","label_sha256").read_text(encoding="utf-8-sig"),
                        float(v["duration_s"]))["centers"] for k,v in rows.items()}
    result = dict(lock=lock["lock"],seal=seal,clips=len(targets),events=sum(map(len,targets.values())),
                  seconds=sum(float(v["duration_s"]) for v in rows.values()), methods={},
                  limits="New speakers and prompts within the same L2-ARCTIC collection. "
                         "Automatic alignments received human review. Midpoints are proxies. "
                         "The three conditions and six texts share recordings and readers.")
    for m in NAMES:
        by_key = {(c,k):a.score(targets[k],v[m]) for c,group in found["detections"].items()
                  for k,v in group.items()}
        result["methods"][m] = dict(
            pooled=a.totals(by_key.values()),
            conditions={c:a.totals([x for (j,k),x in by_key.items() if j==c]) for c in a.CONDITIONS},
            voices={s:a.totals([x for (j,k),x in by_key.items() if k.startswith(s+"/")]) for s in VOICES},
            prompts={t:a.totals([x for (j,k),x in by_key.items() if k.endswith("/"+t)]) for t in TEXTS},
            sensitivity={str(ms):a.totals([a.score(targets[k],v[m],ms/1000)
                                           for group in found["detections"].values()
                                           for k,v in group.items()]) for ms in (30,80)})
    write_once("report.json",result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",choices=("develop","predict","score"))
    stage = parser.parse_args().stage
    if stage == "develop":
        result = develop()
        print(result["lock"],{k:(m["training_f1"],m["cutoff"]) for k,m in result["models"].items()})
    elif stage == "predict":
        print("Sealed",predict())
    else:
        result = evaluate()
        print("Clips",result["clips"],"targets",result["events"])
        for m,panel in result["methods"].items():
            print(m,panel["pooled"],[round(x["f1"],4) for x in panel["conditions"].values()])
