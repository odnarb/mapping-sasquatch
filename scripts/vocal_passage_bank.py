"""Post hoc competing-template check on vocal_passage.py's held-out passages.

Run python -B scripts/vocal_passage_bank.py after that experiment. Only the
64 original target versions are used. For each, score 15 unrelated templates
whose two-word strings are absent from the complete synthesis text. Template
assignment and acoustic conditions are reused, so this is not a new holdout.
No thresholds are changed. Alarm rates apply to the constructed passages.
"""
import json
import math
import re

import numpy as np

import vocal_passage as p
from vocal_passage import bench, vp

LOCK = "e226d55c8ec7ce8d5a56e29b5e676c057e4c111ec9b94fded95204ff05689646"
SIZES = (1,3,7,15)


def labels():
    """Verify that each passage contains exactly its own template text once."""
    phrases = [line.split()[:2] for line in p.FAMILIES["final"]]
    result = []
    for row in p.jobs("final"):
        if row["context"] < 0 or row["variant"] != 0:
            continue
        words = re.findall("[a-z]+", row["text"].lower())
        counts = [sum(words[j:j+2] == target for j in range(len(words)-1)) for target in phrases]
        if sum(counts) != 1 or counts[row["family"]] != 1:
            raise ValueError("The nominal negative set contains another template phrase")
        result.append(row["family"])
    return np.array(result)


def probability(hits, total, k):
    """Exact probability of any alarm under uniformly sampled subsets.

    The templates can be arbitrarily dependent. Each observed passage is
    fixed. Only the choice of k distinct alternatives is randomized.
    """
    if not 1 <= k <= total or not 0 <= hits <= total:
        raise ValueError("Invalid bank size")
    return 1.-math.comb(total-hits, k)/math.comb(total,k)


def merged(mask):
    """Collapse duplicate starts and then merge over templates at the same time."""
    if mask.shape[-2:] != (7,9):
        raise ValueError("Expected seven crops and nine starts")
    same_time = mask.any(axis=1)
    calls = np.zeros((len(mask),57),dtype=bool)
    for i in range(7):
        calls[:,8*i:8*i+9] |= same_time[:,i]
    return p.clusters(calls)


def gallery(refs):
    y = refs.reshape(-1, p.bench.LENGTH).astype(float)/32768.
    rep = bench.windows(bench.normalize(y))
    return {name: rep[name][:,4] for name in ("spectrum", "broad_rank")}


def match(signal, anchors, model):
    """Return donor-median distances for every template with no query label."""
    clips = np.stack([signal[i*p.WIDTH:i*p.WIDTH+p.bench.LENGTH] for i in range(7)])
    normalized = bench.normalize(clips)
    reps = bench.windows(normalized)

    def compare(name):
        q = reps[name].reshape(-1,vp.WIDTH,reps[name].shape[-1])
        d = np.concatenate([vp.distances(q,group) for group in np.array_split(anchors[name],4)],
                           axis=1)
        return np.median(d.reshape(7,9,-1,3),axis=-1).transpose(2,0,1)

    raw = compare("broad_rank")
    ratio = raw/np.maximum(np.median(raw,axis=-1,keepdims=True),1e-12)
    predicted = bench.predict(reps["nuisance"],model)
    frames = (normalized.reshape(7, -1, vp.FRAME)**2).mean(-1)
    quiet = (frames < 1e-4*frames.max(-1,keepdims=True)).mean(-1)
    return {p.METHODS[0]: ratio-predicted[None,:,None], "spectrum": compare("spectrum"),
            "broad_raw": raw, "broad_contrast": ratio, "predicted": predicted, "quiet": quiet}


def training_range(model):
    """Rebuild the original negative-predictor range without fitting anything."""
    pcm,_ = bench.read_session(bench.BASE/"develop", "develop")
    groups = pcm.reshape(len(bench.FAMILIES["develop"]),-1,p.bench.LENGTH+bench.PREFIX)
    observed = []
    for i, group in enumerate(groups):
        blocks = group[3:].astype(float).reshape(-1, 5, p.bench.LENGTH+bench.PREFIX)/32768.
        for condition in bench.DEGRADED:
            x = np.concatenate([bench.scenario(b,condition,bench.SEED+i*100+j)[1:]
                                for j,b in enumerate(blocks)])
            observed.extend(bench.predict(bench.windows(x)["nuisance"],model).tolist())
    return [min(observed),max(observed)]


def below_cutoff(negatives, cutoff):
    """One actual passage exposure per bank. Single-template rate is an average."""
    accepted = negatives <= cutoff
    n,k = negatives.shape[:2]
    alarms = accepted.any(axis=(2,3))
    counts = alarms.sum(axis=1)
    events = merged(accepted)
    minutes = n*p.LONG/vp.SR/60
    return dict(alternative_pairs=n*k, individual_alarms=int(alarms.sum()),
                one_or_more=int((counts > 0).sum()), simultaneous_templates_max=int(counts.max()),
                expected_percent={str(size): 100*float(np.mean([probability(int(r),k,size)
                                                                for r in counts])) for size in SIZES},
                exposure_minutes=minutes, union_merged=events, union_per_hour=events*60/minutes,
                single_per_hour=merged(accepted.reshape(n*k,1,7,9))*60/(minutes*k))


def describe(data, targets, cuts, train):
    mask = np.arange(len(p.FAMILIES["final"]))[None,:] != targets[:,None]
    n = len(targets)
    summary = {}
    for method in (*p.METHODS, "broad_raw", "broad_contrast"):
        values = data[method]
        negatives = values[mask].reshape(n,-1,7,9)
        target_min = values[np.arange(n),targets].min((1,2))
        wrong = negatives.min((2,3))
        ranks = 1+(wrong <= target_min[:,None]+1e-9).sum(1)
        record = dict(top=int((ranks==1).sum()), mean_rank=float(ranks.mean()))
        if method in cuts:
            record["thresholds"] = {key: below_cutoff(negatives, cuts[method][key])
                                    for key in ("frozen","whole1","whole10")}
        if method == p.METHODS[0]:
            # Each false template contributes its single winning crop. The
            # correction is per crop and cannot vary between starts within it.
            won = negatives.min(3).argmin(2)
            hit = wrong <= cuts[method]["whole10"]
            pred = data["predicted"]
            quiet = data["quiet"]
            outside = (pred < train[0]) | (pred > train[1])
            record["diagnostic"] = dict(
                crops=pred.size, predicted_outside_train=int(outside.sum()),
                quiet_quarter=int((quiet >= .25).sum()),
                false_templates=int(hit.sum()),
                winning_prediction_outside=int(outside[np.arange(n)[:,None],won][hit].sum()),
                winning_quiet_quarter=int((quiet[np.arange(n)[:,None],won][hit] >= .25).sum()))
        summary[method] = record
    return summary


def run():
    directory = p.OUT/"final"
    prior = json.loads((directory/"report.json").read_text(encoding="utf8"))
    if prior["lock_sha256"] != LOCK or prior["source_sha256"] != p.digest():
        raise ValueError("Need frozen passage source and result")
    selection = bench.load_lock(bench.BASE/"develop"/"selection.json",bench.code_digest())
    if selection["selection_sha256"] != p.BENCH_LOCK:
        raise ValueError("Unexpected detector")
    model = selection["models"][p.METHODS[0]]
    refs, probes, _, meta = p.session(directory,"final")
    if meta != prior["metadata"]:
        raise ValueError("Fixture drift")
    templates = gallery(refs)
    targets = labels()
    train = training_range(model)
    dataset = {name: {} for name in (*p.FAMILIAR,p.SHIFTED)}
    copies = []
    full_refs = refs.reshape(-1,p.bench.LENGTH).astype(float)/32768.
    for i, block in enumerate(probes.reshape(-1,5,probes.shape[-1])):
        x = block.astype(float)/32768.
        copies.append(max(bench.max_corr(a[4*p.TICK:4*p.TICK+p.WIDTH],x[0,bench.PREFIX:])
                          for a in full_refs))
        for cond in dataset:
            signal = p.waveform(x,cond,p.SEED+i+100000)[0]
            result = match(signal,templates,model)
            for key, value in result.items():
                dataset[cond].setdefault(key,[]).append(value)
        if (i+1)%16 == 0:
            print(i+1,"passages processed",flush=True)
    out = dict(lock_sha256=LOCK, passages=len(targets), train_prediction_range=train,
               max_template_r=max(copies), copy_flags=np.flatnonzero(np.array(copies)>.95).tolist(),
               methods={}, limits="Post hoc. Same short synthetic passages and templates reused. "
               "Text absence is not a phonetic guarantee. False trigger rates depend on these "
               "specific contexts and template count. No field audio.")
    max_diff = 0.
    with np.load(directory/"scans.npz",allow_pickle=False) as original:
        for cond, items in dataset.items():
            arrays = {key: np.stack(v) for key,v in items.items()}
            for name in p.METHODS:
                expected = original[name+"_"+cond][:,0]
                actual = arrays[name][np.arange(len(targets)),targets]
                if not np.isfinite(actual).all():
                    raise ValueError("Nonfinite result")
                max_diff = max(max_diff,float(np.max(abs(expected-actual))))
            out["methods"][cond] = describe(arrays,targets,prior["thresholds"],train)
    if max_diff > 1.e-10:
        raise ValueError(f"Earlier diagonal score mismatch {max_diff}")
    out["max_diagonal_delta"] = max_diff
    p.save(directory/"bank.json",out)
    np.savez_compressed(directory/"bank.npz", targets=targets,
                        **{c+"_"+k: np.stack(v) for c, items in dataset.items() for k,v in items.items()})
    return out


if __name__ == "__main__":
    report = run()
    for condition, panel in report["methods"].items():
        for name in p.METHODS:
            print(condition,name,panel[name]["thresholds"]["whole10"])
