"""Audit CMU ARCTIC cross-prompt retrieval. Run from repository root.

Uses the verified controls in vocal_phone_anchors and the frozen acoustic
features, distances and ordered speaker split in vocal_phone_transfer.
Retain original CMU ARCTIC license files. No field labels are involved.

This is a post hoc sensitivity study. A correct flag means equality to an
automatic label sequence. The known phone boundaries, pauses and template
lengths are unavailable on unlabelled recordings. Voices, gallery requests,
overlapping probes, and the two prompt-fold directions share material.
"""
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass
import hashlib
from itertools import combinations
import json

import numpy as np
import vocal_phone_anchors as anchors
import vocal_phone_transfer as frozen

DEST = frozen.OUT / "phone_skeptic.json"
PAUSES = anchors.PAUSES | {"sil"}
SEED = 825411


@dataclass
class Slots:
    prompt: np.ndarray
    offset: np.ndarray
    count: np.ndarray
    tag: np.ndarray
    length: np.ndarray
    phones: np.ndarray
    mel: np.ndarray
    spills: np.ndarray
    pause: np.ndarray

    def select(self, prompts):
        take = np.isin(self.prompt, prompts)
        return Slots(*(a[take] for a in vars(self).values()))

    def clips(self, train=None):
        x = self.mel
        scale = x if train is None else train
        z = (x-scale.mean(axis=(0,1)))/np.maximum(scale.std(axis=(0,1)), .05)
        return frozen.Clips(self.prompt, self.tag, self.length,
                            frozen.norm(z.mean(axis=1)), frozen.norm(z))


def extract(items, width, crop=False):
    """Keep template offsets before dropping spans with pauses.

    Frame centres selected as in the frozen code. 'crop' moves edge frames
    to the closest full 25 ms frame inside the nominated interval.
    """
    records = []
    for prompt, labels, mel, times in items:
        n = sum(tag not in PAUSES for _,_,tag in labels)
        slot = -1
        for i in range(len(labels)-width+1):
            if labels[i][2] in PAUSES:
                continue
            slot += 1
            group = labels[i:i+width]
            if any(tag in PAUSES for _,_,tag in group):
                continue
            left, right = group[0][0], group[-1][1]
            step = times[1]-times[0]
            points = left+(np.arange(frozen.PARTS)+.5)*(right-left)/frozen.PARTS
            idx = np.rint(points/step).astype(int).clip(0, len(times)-1)
            lo = np.searchsorted(times, left+.0125-1e-10)
            hi = np.searchsorted(times, right-.0125+1e-10, side="right")-1
            if lo > hi:
                raise ValueError("No whole frame inside interval")
            spill = idx[0]<lo or idx[-1]>hi
            near_pause = (idx[0]<lo and i>0 and labels[i-1][2] in PAUSES) or (
                idx[-1]>hi and i+width<len(labels) and labels[i+width][2] in PAUSES)
            if crop:
                idx = idx.clip(lo,hi)
            tag = " ".join(t[2] for t in group)
            profile = [round((b-a)*frozen.SR) for a,b,_ in group]
            records.append((prompt,slot,n,tag,right-left,profile,mel[idx],spill,near_pause))
    arrays = [np.array(v, dtype=np.float32 if i==6 else None)
              for i,v in enumerate(zip(*records))]
    return Slots(*arrays)


def baseline(q, g):
    # An annotation-only profile uses more timing information than the acoustic search.
    x, y = np.log(q.phones.astype(float)), np.log(g.phones.astype(float))
    return ((x[:,None,:]-y[None,:,:])**2).mean(axis=-1)


def lookup(q, g, prompt):
    """Shared-template lookup without audio or access to the phone identities."""
    by = "prompt" if prompt else "count"
    tied = ((getattr(q,by)[:,None]==getattr(g,by)) & (q.offset[:,None]==g.offset))
    size = tied.sum(axis=1)
    good = (tied & (q.tag[:,None]==g.tag)).sum(axis=1)
    return int((size>0).sum()), float((good/np.maximum(1,size)).sum())


def trial(q, g, dist):
    """Independent masked, tie-aware scoring. A tie is never broken by table order."""
    valid = q.prompt[:,None]!=g.prompt
    if not valid.any(axis=1).all() or not np.isfinite(dist).all():
        raise ValueError("Need finite distances and another prompt")
    d = np.where(valid,dist,np.inf)
    best = d.min(axis=1)
    tied = d==best[:,None]
    truth = valid & (q.tag[:,None]==g.tag)
    credit = np.sum(truth & tied,axis=1)/tied.sum(axis=1)
    return best,truth.any(axis=1),credit,tied


def budget_credit(distance, credit, n):
    """Expected correct at a fixed alert budget, splitting cutoff ties."""
    if n==0:
        return 0.
    cutoff = np.partition(distance,n-1)[n-1]
    before = distance<cutoff
    return float(credit[before].sum()+(n-before.sum())*credit[distance==cutoff].mean())


def template_grid(voices):
    """Label each shared prompt position once and preserve its speaker availability."""
    keys = {}
    have = defaultdict(list)
    tags = []
    ids = []
    for v,bank in enumerate(voices):
        row = []
        for p,i,t in zip(bank.prompt,bank.offset,bank.tag):
            if (p,i) not in keys:
                keys[p,i] = len(tags)
                tags.append(t)
            k = keys[p,i]
            if tags[k]!=t or v in have[k]:
                raise ValueError("Inconsistent speech template")
            have[k].append(v)
            row.append(k)
        ids.append(np.array(row))
    groups = defaultdict(list)
    for (p,i),k in sorted(keys.items()):
        groups[p,tuple(have[k])].append(k)
    return ids,np.unique(tags,return_inverse=True)[1],list(groups.values())


def rotations(tags,groups,reps,rng):
    """Move labels jointly across test voices and roles, within prompt/mask cells.

    Every directed pairing retains its count of present and absent probes.
    Labels are rotated as entire windows. This breaks some relations between
    neighbouring windows. The comparison is descriptive, not an exchangeability
    claim about speech, and conditions on the fitted development thresholds.
    """
    out = np.tile(tags.astype(np.int32), (reps,1))
    for cell in groups:
        shifts = rng.integers(len(cell),size=(reps,1))
        out[:,cell] = tags[cell][(np.arange(len(cell))+shifts)%len(cell)]
    return out


def rotation_report(samples,edges,tags):
    if not edges:
        return None
    q,g = np.array(edges).T
    correct = int(np.sum(tags[q]==tags[g]))
    null = np.sum(samples[:,q]==samples[:,g],axis=1)
    return dict(observed=correct,mean=float(null.mean()),max=int(null.max()),
                at_least=int(np.sum(null>=correct)),draws=len(null))


def votes(calls):
    """Require the same gallery label for one query position across distinct voices."""
    groups = defaultdict(dict)
    for qv,qi,gv,pred,ok in calls:
        group = groups[qv,qi,pred]
        if gv in group:
            raise ValueError("Duplicate source vote")
        group[gv] = ok
    if any(len(set(t.values()))!=1 for t in groups.values()):
        raise ValueError("Inconsistent vote truth")
    result = {}
    for m in range(1,5):
        keep = [next(iter(y.values())) for y in groups.values() if len(y)>=m]
        result[m] = dict(groups=len(keep),correct=int(sum(keep)))
    return result


def summary_counts(counter):
    return {str(k):int(v) for k,v in sorted(counter.items())}


def distinct_hits(hits,width):
    """Collapse reciprocal retrievals and overlapping portions of one template run.

    Count a shared run once across voices when windows follow the same diagonal
    of a pair of prompt templates and overlap in both. These descriptive counts
    are still dependent (e.g., multiple runs can use the same utterance).
    """
    recordings, templates = set(),set()
    for x,y in hits:
        if x[0]==y[0]:
            raise ValueError("Expected cross-prompt retrieval")
        a,b = sorted((x,y))
        recordings.add((a,b))
        templates.add((a[:2],b[:2]))
    runs = 0
    last = {}
    for (p,i),(q,j) in sorted(templates):
        key = p,q,j-i
        if key not in last or i-last[key]>=width:
            runs += 1
        last[key] = i
    return dict(unique_clip_pairs=len(recordings), mutual_pairs=len(hits)-len(recordings),
                unique_template_pairs=len(templates), overlapping_runs_collapsed=runs)


def evaluate(slots, train_prompts, test_prompts, fixed=False, audit=False, reps=9999,
             speaker_train=False):
    if speaker_train and (fixed or set(train_prompts) & set(test_prompts)):
        raise ValueError("Speaker adaptation requires disjoint prompt sets")
    dev = [s.select(train_prompts) for s in slots[:2]]
    test = [s.select(test_prompts) for s in slots[2:]]
    scale = np.concatenate([s.mel for s in dev]) if fixed else None
    if audit:
        ids,tags,groups = template_grid(test)
        samples = rotations(tags,groups,reps,np.random.default_rng(SEED))
    calibration = defaultdict(list)
    records = defaultdict(list)
    for block in (dev,test):
        if speaker_train and block is test:
            # Extra unlabelled profile material from each new voice. As in the
            # frozen search, phone segment boundaries are assumed known.
            clips = [s.clips(orig.select(train_prompts).mel) for s,orig in zip(test,slots[2:])]
        else:
            clips = [s.clips(scale) for s in block]
        for i,j in combinations(range(len(block)),2):
            methods = dict(frozen.distances(clips[i],clips[j]))
            if audit:
                methods["phone_durations"] = baseline(block[i],block[j])
            for name,d in methods.items():
                if not audit and name not in {"aligned","dtw"}:
                    continue
                for a,b,m in ((i,j,d),(j,i,d.T)):
                    best,present,credit,ties = trial(block[a],block[b],m)
                    if block is dev:
                        calibration[name].extend(best[~present])
                    else:
                        records[name].append((a,b,best,present,credit,ties))
    ans = {}
    budgets = []
    for method,rows in records.items():
        cutoff = sorted(calibration[method])[int(.05*len(calibration[method]))]
        best,yes,credit = [np.concatenate(v) for v in list(zip(*rows))[2:5]]
        accept = best<cutoff
        n = int(accept.sum())
        nc = float(credit[accept].sum())
        ans[method] = dict(cutoff=float(cutoff), dev_absent=len(calibration[method]),
                           present=int(yes.sum()), absent=int((~yes).sum()),
                           correct_top=float(credit.sum()), accepted=n, correct=nc,
                           wrong_present=float((1-credit[yes & accept]).sum()),
                           false_absent=int((accept & ~yes).sum()))
        budgets.append((ans[method],best,credit))
        if method not in {"aligned","dtw","static","reversed"}:
            continue
        if any((r[-1].sum(1)!=1).any() for r in rows):
            raise ValueError("Acoustic ties unsupported in consensus audit")
        pairs,types,by_voice = Counter(),Counter(),Counter()
        calls,edges,hits = [],[],[]
        spill = Counter()
        for a,b,d,p,c,wins in rows:
            q,g = test[a],test[b]
            for i in np.flatnonzero(d<cutoff):
                j = int(wins[i].argmax())
                ok = bool(c[i])
                calls.append((a,i,b,g.tag[j],ok))
                if audit:
                    edges.append((ids[a][i],ids[b][j]))
                if ok:
                    hits.append(((q.prompt[i],q.offset[i],a),(g.prompt[j],g.offset[j],b)))
                    pairs["-".join(map(str,sorted((q.prompt[i],g.prompt[j]))))] += 1
                    types[q.tag[i]] += 1
                    by_voice[anchors.SPEAKERS[2+a]] += 1
                    spill["either_frame_edge"] += int(q.spills[i] or g.spills[j])
                    spill["either_pause_edge"] += int(q.pause[i] or g.pause[j])
        row = ans[method]
        row.update(hits_by_prompt_pair=summary_counts(pairs),
                   hits_by_query_voice=summary_counts(by_voice),
                   hits_by_template_label=summary_counts(types),
                   distinct=distinct_hits(hits,test[0].phones.shape[1]),
                   consensus=votes(calls))
        if audit:
            row["spill"] = summary_counts(spill)
            row["joint_label_rotation"] = rotation_report(samples,edges,tags)
    for row,d,c in budgets:
        row["correct_at_dtw_alert_budget"] = budget_credit(d,c,ans["dtw"]["accepted"])
    return ans


def exposure(banks):
    rows = banks[2:]
    info = dict(single_voice_windows=sum(len(r.tag) for r in rows),
                edge_spill=sum(int(r.spills.sum()) for r in rows),
                pause_spill=sum(int(r.pause.sum()) for r in rows))
    for key in ("prompt","count"):
        counts = [lookup(a,b,key=="prompt") for a in rows for b in rows if a is not b]
        info[key+"_and_offset"] = dict(returned=sum(c[0] for c in counts),
                                       correct=sum(c[1] for c in counts))
    return info


def run():
    anchors.inventory()
    items = defaultdict(list)
    with (frozen.BASE/"provenance.csv").open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        x,labels = frozen.utterance(frozen.BASE,row)
        p = anchors.PROMPTS.index(row["utterance"])+1
        items[row["speaker"]].append((p,labels,*frozen.features(x)))
    result = dict(source=hashlib.sha256((frozen.BASE/"provenance.csv").read_bytes()).hexdigest(),
                  seed=SEED, test_voices=anchors.SPEAKERS[2:],
                  limits="Post hoc controls on automatic templates. Correlated tests. "
                         "Joint rotations preserve availability and prompt, not a speech null. "
                         "Same prompt lookup is a leakage demonstration, never used by DTW. "
                         "Half folds shrink the gallery and change the frequency of present targets.",
                  widths={})
    full = tuple(range(1,11))
    halves = full[:5],full[5:]
    for width in (3,4):
        banks = [extract(items[v],width) for v in anchors.SPEAKERS]
        out = dict(exposure=exposure(banks),full=evaluate(banks,full,full,audit=True))
        if width==3:
            reduced = tuple(p for p in full if p!=7)
            cropped = [extract(items[v],width,crop=True) for v in anchors.SPEAKERS]
            out["without_07"] = evaluate(banks,reduced,reduced,audit=True)
            out["whole_frames"] = evaluate(cropped,full,full)
            out["dev_scaling"] = evaluate(banks,full,full,fixed=True)
            for a,b in (halves,halves[::-1]):
                out[f"dev_scaling_hold_{b[0]}_{b[-1]}"] = evaluate(banks,a,b,fixed=True)
                out[f"speaker_scaling_hold_{b[0]}_{b[-1]}"] = evaluate(banks,a,b,speaker_train=True)
        result["widths"][width] = out
    return result


if __name__ == "__main__":
    study = run()
    DEST.parent.mkdir(parents=True,exist_ok=True)
    DEST.write_text(json.dumps(study,indent=2,allow_nan=False)+"\n", encoding="utf8")
    for n,out in study["widths"].items():
        print(n,out["exposure"])
        for panel,scores in out.items():
            if panel!="exposure":
                print(panel,[(m,s["correct"],s["accepted"],s["correct_at_dtw_alert_budget"])
                             for m,s in scores.items()])
