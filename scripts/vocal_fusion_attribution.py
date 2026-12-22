"""Decompose the previous selected eight-bin order result by peak support.

Run after vocal_fusion_agreement.py, vocal_acoustic_bins.py, vocal_bin_order.py,
vocal_bin_skeptic.py and vocal_field_order.py. Reuse the original A-to-B
direction, eight centers, censoring and predictors. No new search or tests.
This is a post-selection sensitivity, not independent validation. Different
detectors can give different results even with identical input waveforms.
"""
import json

import numpy as np

import vocal_acoustic_bins as bins
import vocal_bin_skeptic as skeptic
import vocal_field_fusion as field
from vocal_fusion_agreement import close
from vocal_short_replays import load_audio

A,B = skeptic.A,skeptic.B
OUTPUT = field.DEST/"attribution.json"
ORDER = field.OUT/"field_order.json"
INDEX = field.OUT/"reuse_index.json"


def labels(rows,labels,criterion,ms=30):
    """Membership in the original whole-track detection set, before masks."""
    times = np.array([r["time"] for r in rows])
    other = np.asarray(labels[criterion])
    return close(other,times,ms/1000)<len(other)


def edges(rows,flags):
    """Do not bridge a missing center, exclusion, or break between runs."""
    if len(rows)!=len(flags):
        raise ValueError("Length mismatch")
    i = np.flatnonzero(np.diff([r["run"] for r in rows])==0)
    x = np.array([r["bin"] for r in rows],int)
    tag = np.asarray(flags,int)
    code = tag[i]+tag[i+1]
    k = skeptic.K
    return np.bincount(code*k*k+x[i]*k+x[i+1],minlength=3*k*k).reshape(3,k,k)


def pieces(train,test):
    """Attribute the original predictor without re-estimating it per group."""
    if not np.any(train) or not np.any(test):
        return None
    obj = {}
    for k,y in zip(("neither","one","both","all"),[*test,test.sum(0)]):
        count = int(y.sum())
        if not count:
            obj[k] = dict(events=0)
            continue
        gain,repeat = skeptic.information(train,y)
        same = y.trace()
        obj[k] = dict(events=count,same=int(same),bits=float(gain.sum()),
                      per_transition=float(gain.sum()/count),
                      bits_vs_repeat=float(repeat.sum()),
                      per_transition_vs_repeat=float(repeat.sum()/count))
    return obj


def transfer(train,test):
    totals = pieces(train.sum(0),test)
    for i,name in ((0,"neither"),(2,"both")):
        subset = np.zeros_like(test)
        subset[i] = test[i]
        value = pieces(train[i],subset)
        totals["restricted_"+name] = value and value["all"]
    return totals


def project(inv,groups,old,side):
    data = old["models"][str(skeptic.K)]
    c = np.asarray(data["centers"])
    result = {}
    for key in (A,B):
        row = inv[key]
        signal = load_audio(row,int(row["selected_channel"])^side)
        _,power = bins.envelopes(signal)
        result[key] = {}
        for old_name,detector in [("env4","energy"),("env2","loose"),
                                  ("spec40","spectral40"),("combined","combined")]:
            times = np.asarray(groups[key][detector])
            ix = np.rint((times*bins.SR-bins.WIN/2)/bins.HOP).astype(int)
            features = bins.hellinger(power[ix])
            events = bins.assign(times,features,c,data["gate2"],old["spans"][key],len(signal)/bins.SR)
            if side==0 and old_name!="combined":
                original = data["tracks"][key][old_name]
                for k in ("run","time","bin","within"):
                    if [e[k] for e in events] != [e[k] for e in original]:
                        raise ValueError("Original event sequence not reproduced")
            result[key][old_name] = events
    return result


def order_diagnostic(events):
    """How often do the earlier top spectrum pairs have energy-selected times?"""
    sample = json.loads(ORDER.read_text())
    if sample["index_sha256"]!=skeptic.digest(INDEX):
        raise ValueError("Field order index changed")
    groups = {}
    for alternate in (False,True):
        by_detector = {}
        for det in ("energy","combined"):
            # Deduplicate pairs repeated across overlapping queue definitions.
            pairs = {tuple(tuple(p[k]) for k in ("query","anchor"))
                     for row in sample["results"] if row["alternate"]==alternate
                     for p in row["methods"]["spectrum"]["best"]}
            centers = {c for pair in pairs for c in pair}
            supported = set()
            for key,t in centers:
                sides = events[key]
                times = np.asarray(sides[int(alternate and len(sides)>1)][det])
                if (np.abs(times-t)<=.0300001).any():
                    supported.add((key,t))
            by_detector[det] = dict(centers=len(centers),supported=len(supported),pairs=len(pairs),
                                    both=sum(set(p)<=supported for p in pairs))
        groups["alternate" if alternate else "selected"] = by_detector
    return groups


def run():
    inv,_,events,seal = field.read_cache()
    data = json.loads(skeptic.SOURCE.read_text())
    original = json.loads(skeptic.ORDER.read_text())
    if (skeptic.digest(skeptic.SOURCE)!=original["source_hash"]
            or skeptic.digest(skeptic.QUEUE)!=data["queue_hash"]):
        raise ValueError("Source changed")
    selected = min(original["tests"],key=lambda v:v["tail"])
    if (selected["detector"],selected["size"],selected["target"],selected["metric"])!=(
            "spec40",8,B,"transition"):
        raise ValueError("Original selection differs")
    report = dict(events=seal,original=selected,bin_hash=original["source_hash"],
                  order_hash=skeptic.digest(ORDER),centers=order_diagnostic(events),cases={},
                  note="Exploratory. A to B only. Both sides re-use recordings and masks. "
                       "Rows contributing to all/neither/one/both share one predictor. Restricted "
                       "rows use only similarly supported training and test edges. No events bridged. "
                       "Support by either amplitude detector within 30 ms is tested separately.")
    for side in (0,1):
        groups = {k:events[k][side] for k in (A,B)}
        rows = project(inv,groups,data,side)
        output = {}
        for method in ("spec40","combined","env2","env4"):
            targets = ("energy","loose","combined") if method=="spec40" else ("energy",)
            output[method] = {}
            for target in targets:
                cells = []
                for key in (A,B):
                    seq = rows[key][method]
                    flags = labels(seq,groups[key],target)
                    cells.append(edges(seq,flags))
                    reference = skeptic.observed(skeptic.sequences(seq))
                    if not np.array_equal(cells[-1].sum(0),reference):
                        raise ValueError("Transition attribution mismatch")
                output[method][target] = transfer(*cells)
        if side==0:
            row = output["spec40"]["energy"]["all"]
            if (abs(row["per_transition"]-selected["bits"])>1e-10
                    or row["events"]!=selected["n"]):
                raise ValueError("Previous selected gain differs")
        report["cases"]["alternate" if side else "selected"] = output
    field.write_once(OUTPUT,report)
    return report


if __name__=="__main__":
    result = run()
    for side,panel in result["cases"].items():
        for method,data in panel.items():
            print(side,method,data["energy"]["all"])
    print(result["centers"])
