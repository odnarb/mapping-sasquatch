"""Known-boundary transfer test on a new set of readers and sentences.

Uses reviewed L2-ARCTIC (Zhao et al., Interspeech 2018, CC BY-NC 4.0).
See vocal_reviewed_anchors for metadata. Controls, not field assignments.
Calibrate each threshold on six prompts from 12 speakers. Evaluate once
on another six prompts and 12 speakers, after freezing code and parameters.
Lookup requires a different speaker AND sentence for every comparison.
"""
from collections import defaultdict
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re

import numpy as np
import vocal_reviewed_anchors as r
import vocal_phone_transfer as p

BASE = r.BASE
TEST = BASE.with_name("l2_holdout")
DEST = p.OUT/"phone_validation"
METHODS = ("aligned","dtw","static","reversed","margin","density","reciprocal")
K = 5
ALPHA = .05


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_rows(base):
    with (base/"provenance.csv").open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if len(rows) != 72 or len({v["speaker"] for v in rows}) != 12 or len({v["utterance"] for v in rows}) != 6:
        raise ValueError("Expected a 12 by 6 cohort")
    for cols in (("speaker","utterance"),("pcm_sha256",)):
        if len(set(tuple(row[k] for k in cols) for row in rows)) != len(rows):
            raise ValueError("Duplicate audio or ID")
    return rows


def ensure_disjoint(train, test):
    for col in ("speaker","utterance","pcm_sha256","prompt_sha256"):
        if {s[col] for s in train} & {s[col] for s in test}:
            raise ValueError("Overlapping "+col)


def load_cohort(base,rows):
    items = defaultdict(list)
    for row in rows:
        wav = p.verify(base,row,"relative_path","sha256")
        lab = p.verify(base,row,"label_path","label_sha256")
        text = lab.read_text(encoding="utf-8-sig")
        r.tier(text,float(row["duration_s"]))
        raw = re.findall(r'name\s*=\s*"phones"(.*?)(?:item \[\d+\]:|$)',text,re.S)[0]
        labels = []
        for a,b,v in r.INTERVAL.findall(raw):
            value,_ = r.phone(v)
            if value in r.PAUSES or value == "err":
                value = "pau"
            labels.append((float(a),float(b),value))
        x = r.decode(wav)
        items[row["speaker"]].append((row["utterance"],labels,*p.features(x)))
    return [p.bank(items[key],3) for key in sorted(items)]


def competitors(d, allowed, k=K):
    """Subtract the cost of competitors in the same search space."""
    if (allowed.sum(axis=1)<k).any() or (allowed.sum(axis=0)<k).any():
        raise ValueError("Too few candidates")
    z = np.where(allowed,d,np.inf)
    nearest = np.partition(z,k-1,axis=1)[:,:k]
    margin = nearest.copy()
    margin.sort(axis=1)
    m = np.where(z <= margin[:,0,None],z-margin[:,1,None],z-margin[:,0,None])
    # Tied nearest results get zero margin, no forced tie breaking.
    avg = nearest.mean(axis=1)[:,None]
    col = np.partition(z,k-1,axis=0)[:k].mean(axis=0)
    density = 2*z - avg - col
    mutual = (z == z.min(axis=0)) & (z == z.min(axis=1,keepdims=True))
    return dict(margin=m,density=density,reciprocal=np.where(mutual,z,np.inf))


def collect(banks):
    groups = defaultdict(list)
    for i,a in enumerate(banks):
        for j in range(i+1,len(banks)):
            b = banks[j]
            allowed = a.prompt[:,None] != b.prompt[None,:]
            for method, d in p.distances(a,b):
                if method == "duration":
                    continue
                for rev in (0,1):
                    x,y,mat,mask = (a,b,d,allowed) if not rev else (b,a,d.T,allowed.T)
                    scores = {method:mat}
                    if method == "aligned":
                        scores.update(competitors(mat,mask))
                    for key,loss in scores.items():
                        skip = ~np.isfinite(np.where(mask,loss,np.inf).min(axis=1))
                        # Give an abstaining row no top-1 credit. Preserve the
                        # eligible set and true presence even if all are rejected.
                        with np.errstate(invalid="ignore"):
                            val = p.scores(x,y,loss,True)
                        val[skip,2] = 0.
                        groups[key].append(np.column_stack([val,np.full(len(val),j if rev else i)]))
    return {k:np.concatenate(groups[k]) for k in METHODS}


def operating_point(data, limit=None):
    best, present, credit, chance, pool, speaker = data.T
    yes = present > 0
    if limit is None:
        null = np.sort(best[~yes])
        if len(null) == 0:
            raise ValueError("Need absent probes")
        limit = float(null[int(ALPHA*len(null))])
        if not np.isfinite(limit):
            limit = 1.e20
    hit = best < limit
    n_accept = int(hit.sum())
    correct = float(credit[hit].sum())
    return dict(cutoff=limit,queries=len(best),present=int(yes.sum()),absent=int((~yes).sum()),
                top_right=float(credit.sum()),chance_right=float(chance.sum()),mean_pool=float(pool.mean()),
                accepted=n_accept,correct=correct,incorrect_present=float((1-credit[hit & yes]).sum()),
                accepted_absent=int((hit & ~yes).sum()),precision=correct/n_accept if n_accept else None,
                by_reader=[dict(present=int((yes & (speaker==k)).sum()),
                                hits=float(credit[hit & (speaker==k)].sum()),
                                alerts=int((hit & (speaker==k)).sum())) for k in sorted(set(speaker))])


def sources():
    return {Path(k.__file__).name:digest(k.__file__) for k in (r,p,r.a)} | {"validation":digest(__file__)}


def run(stage):
    DEST.mkdir(exist_ok=True,parents=True)
    lock = DEST/"design.json"
    train = load_rows(BASE)
    test = load_rows(TEST)
    ensure_disjoint(train,test)
    key = dict(code=sources(),calibration=digest(BASE/"provenance.csv"),
               test=digest(TEST/"provenance.csv"),methods=list(METHODS),k=K,alpha=ALPHA,
               units=3,primary="density vs aligned, accepted correct / all alerts, correct / present",
               caveat="Overlapping windows. Reviewed timing and phone identities are fallible. All 132 ordered reader pairs per cohort share prompts and readers.")
    if stage == "calibrate":
        if lock.exists():
            raise ValueError("Design already exists")
        record = {}
    else:
        record = json.loads(lock.read_text(encoding="utf-8"))
        if key != record["spec"]:
            raise ValueError("Calibration has changed")
    banks = load_cohort(BASE,train) if stage == "calibrate" else load_cohort(TEST,test)
    raw = collect(banks)
    result = {}
    for method, data in raw.items():
        threshold = record["metrics"][method]["cutoff"] if record else None
        v = operating_point(data,threshold)
        result[method] = v
        print(method,*[v[k] for k in ("queries","present","top_right","accepted","correct","accepted_absent")])
    obj = dict(spec=key,metrics=result)
    dest = lock if stage == "calibrate" else DEST/"holdout.json"
    dest.write_text(json.dumps(obj,indent=2,allow_nan=False)+"\n",encoding="utf8")
    print(stage,digest(dest))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",choices=["calibrate","test"])
    run(parser.parse_args().stage)
