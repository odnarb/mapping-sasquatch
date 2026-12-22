"""Single-stream identifiability and segmentation controls on GAP timings.

Run python -B scripts/vocal_timing_skeptic.py after preparing gap_timing.csv.
Input: McKenzie Braley and Gabriel Murray, Group Affect and Performance
(GAP) Corpus, GIFT 2018. https://sites.google.com/view/gap-corpus/home
CC BY-NC 4.0, https://creativecommons.org/licenses/by-nc/4.0/
Use only the attributed four-column timing derivative from commit
be5e41e61b04f19fb15ee410dd8cce630238870d and its local provenance.
Here the zero-duration event is omitted. We recalculate integer decisecond
intervals, construct counterfactual segmentations and phase-shift streams.
Only private summaries are written. No transcripts, audio or listener keys.

An adjacent change is not necessarily a reply. Bounds assume that each
individual has nonoverlapping intervals and a known upper limit on the
number of individuals. Times are exact only on the reported grid. Circular
shifts preserve each speaker's event pattern but break shared clock phase.
A second model independently shuffles durations and silences within each
speaker and chooses a random start phase. These are descriptive controls,
not exchangeability or causality tests.
"""
import argparse
import csv
import hashlib
import json
import re

import numpy as np

from vocal_scan import ROOT, OUT

BASE = ROOT/"controls"/"timing"/"gap"
DEST = OUT/"timing_skeptic.json"
SHA = "7acc52bb5525fb49c9a3e4c524f3cc45ef17008ebfe396c5608a615a7375550d"
SEED = 271219


def ticks(text):
    found = re.fullmatch(r"(\d+):([0-5]\d)\.(\d)", text)
    if not found:
        raise ValueError("Expected mm:ss.t")
    m,s,t = map(int, found.groups())
    return 600*m+10*s+t


def validate(a, b):
    if (a.ndim != 1 or a.shape != b.shape or not len(a) or np.any(b<=a)
            or np.any(np.diff(a)<0) or a[0]<0 or a.dtype.kind!="i" or b.dtype.kind!="i"):
        raise ValueError("Need positive intervals in chronological start order")


def read_gap():
    meta = json.loads((BASE/"provenance.json").read_text(encoding="utf8"))
    path = BASE/"gap_timing.csv"
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    if sha != SHA or sha != meta["derived_file"]["sha256"]:
        raise ValueError("Unexpected timing derivative")
    groups, omitted = {}, []
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            meeting, voice, _ = row["Participant"].split(".")
            a, b = ticks(row["Start"]), ticks(row["End"])
            if b==a:
                omitted.append(row["Participant"])
                continue
            groups.setdefault(int(meeting), []).append((a,b,voice))
    if len(groups)!=28 or omitted!=meta["validation"]["zero_length_exclude_for_timing"]:
        raise ValueError("Unexpected meeting or exclusion")
    result = {}
    for meeting, rows in groups.items():
        a,b,labels = zip(*rows)
        a,b = np.asarray(a),np.asarray(b)
        validate(a,b)
        _, voices = np.unique(labels, return_inverse=True)
        for v in np.unique(voices):
            if np.any(a[voices==v][1:] < b[voices==v][:-1]):
                raise ValueError("Overlapping annotations for one voice")
        result[meeting] = a,b,voices
    return result


def assign(a, b, k, maximize):
    """Construct a feasible minimum- or maximum-change interval coloring.

    At start i each active interval occupies one distinct voice. There are
    k-active free voices, independent of earlier choices. If the preceding
    voice is still active a change is mandatory. Otherwise keeping it is
    feasible, and switching is feasible exactly when another voice is free.
    Consequently each local extremum can be realized simultaneously.
    """
    validate(a,b)
    end = np.full(k, -1, dtype=int)
    labels = np.empty(len(a), dtype=int)
    for i,(lo,hi) in enumerate(zip(a,b)):
        free = np.flatnonzero(end<=lo)
        if not len(free):
            raise ValueError("Too few voices for simultaneous intervals")
        choice = free[0]
        if i:
            options = free[(free!=labels[i-1]) if maximize else (free==labels[i-1])]
            if len(options):
                choice = options[0]
        labels[i] = choice
        end[choice] = hi
    return labels


def bounds(a,b,k):
    low, high = [assign(a,b,k,flag) for flag in (False,True)]
    active = np.arange(len(a))-np.searchsorted(np.sort(b),a,side="right")
    minimum = a[1:]<b[:-1]
    forced_same = ~minimum & (active[1:]==k-1)
    if (not np.array_equal(np.diff(low)!=0, minimum) or
            not np.array_equal(np.diff(high)==0, forced_same)):
        raise AssertionError("Infeasible change bounds")
    return dict(min_change=float(minimum.mean()), max_change=float(1-forced_same.mean()),
                forced_changes=int(minimum.sum()), forced_stays=int(forced_same.sum()),
                simultaneous=int(1+active.max()),
                overlap_beyond_one_tick=float((a[1:]<b[:-1]-1).mean()))


def serialize(a,b):
    """One-stream alternative with identical distinct starts and occupied union."""
    validate(a,b)
    # Retain one cut per distinct start. An earlier interval may outlast a
    # later one, hence the running maximum instead of simply the previous end.
    last = np.r_[a[1:]!=a[:-1], True]
    x = a[last]
    y = np.maximum.accumulate(b)[last]
    y[:-1] = np.minimum(y[:-1],x[1:])
    validate(x,y)
    return x,y


def merge(a,b,bridge):
    """Collapse overlapping or touching intervals and bridge short pauses."""
    validate(a,b)
    if bridge<0:
        raise ValueError("Negative pause tolerance")
    busy = np.maximum.accumulate(b)
    cut = a[1:]>busy[:-1]+bridge
    return a[np.r_[True,cut]],busy[np.r_[cut,True]]


def cut_busy(a,b,length):
    """One monophonic activity trace arbitrarily divided into fixed clips."""
    if length<=0:
        raise ValueError("Need positive cut length")
    u,v = merge(a,b,0)
    count = (v-u+length-1)//length
    index = np.repeat(np.arange(len(u)),count)
    base = np.repeat(np.cumsum(count)-count,count)
    x = u[index]+length*(np.arange(len(index))-base)
    return x,np.minimum(x+length, v[index])


def gap_stats(a,b):
    validate(a,b)
    if len(a)<2:
        raise ValueError("Need at least two starts")
    gap = a[1:]-b[:-1]
    busy_gap = a[1:]-np.maximum.accumulate(b)[:-1]
    return dict(events=len(a), short_onset=float((np.diff(a)<=5).mean()),
                overlap=float((gap<0).mean()), touch=float((gap==0).mean()),
                near=float(((gap>=0)&(gap<=2)).mean()),
                near_excluding_zero=float(((gap>0)&(gap<=2)).mean()),
                # Individual-pair sensitivity to independent half-tick endpoint rounding.
                near_certain_one_tick=float((gap==1).mean()),
                near_possible_one_tick=float(((gap>=-1)&(gap<=3)).mean()),
                near_after_union=float(((busy_gap>=0)&(busy_gap<=2)).mean()))


def meeting_stats(a,b,labels):
    k = len(np.unique(labels))
    tie_reverse = np.lexsort((-np.arange(len(a)),a))
    x,y = serialize(a,b)
    u,v = merge(a,b,0)
    if int((y-x).sum())!=int((v-u).sum()):
        raise AssertionError("Occupied duration changed")
    change = labels[1:]!=labels[:-1]
    separate = np.diff(a)>0
    short = np.diff(a)<=5
    near = (a[1:]>=b[:-1]) & (a[1:]<=b[:-1]+2)
    def predict(marker):
        hits = int(np.sum(change & marker))
        return dict(hits=hits, positives=int(marker.sum()),
                    precision=hits/int(marker.sum()) if marker.any() else None,
                    recall=hits/int(change.sum()) if change.any() else None)
    result = dict(speakers=k, pairs=len(change), changes=int(change.sum()),
                  change=float(change.mean()), ties=int((~separate).sum()),
                  change_without_start_ties=float(change[separate].mean()),
                  short_onset_change=predict(short), near_change=predict(near),
                  lower_upper=bounds(a,b,k),
                  reversed_ties=bounds(a[tie_reverse],b[tie_reverse],k),
                  segments=dict(original=gap_stats(a,b), serialized=gap_stats(x,y)))
    for bridge in (0,2,5):
        result["segments"][f"merge_{bridge}"] = gap_stats(*merge(a,b,bridge))
    for length in (5,10,20):
        result["segments"][f"cut_{length}"] = gap_stats(*cut_busy(a,b,length))
    return result


def circular(a,b,labels,offsets):
    """Rigid phase offsets per speaker, with no clipping at the wrap boundary.

    Each comparison includes the last-to-first adjacency. The same period
    and seam are used for the original and every perturbed meeting.
    """
    validate(a,b)
    if (offsets.ndim!=2 or not len(offsets) or min(labels)<0 or
            max(labels)>=offsets.shape[1] or labels.shape!=a.shape):
        raise ValueError("Invalid phase offsets or speaker IDs")
    period = b.max()
    starts = (a+offsets[:,labels])%period
    return circular_stats(starts,np.broadcast_to(b-a,starts.shape),labels,period)


def independent(a,b,labels,draws,rng):
    """Synthesize streams with no speaker responding to any other stream.

    Preserve every speaker's multiset of durations and of cyclic silences.
    No simulated interval depends on any other speaker's times or labels
    after conditioning on these marginal constraints and the horizon.
    """
    validate(a,b)
    period = b.max()
    starts = np.empty((draws,len(a)),dtype=int)
    duration = np.empty_like(starts)
    for speaker in np.unique(labels):
        idx = np.flatnonzero(labels==speaker)
        d = b[idx]-a[idx]
        g = np.r_[a[idx[1:]],a[idx[0]]+period]-b[idx]
        if np.any(g<0):
            raise ValueError("One active event per speaker required")
        shape = (draws,len(idx))
        length = rng.permuted(np.broadcast_to(d,shape),axis=1)
        silence = rng.permuted(np.broadcast_to(g,shape),axis=1)
        step = length+silence
        phase = rng.integers(0,period,size=(draws,1))
        starts[:,idx] = (phase+np.cumsum(step,axis=1)-step)%period
        duration[:,idx] = length
    return starts,duration


def circular_stats(starts,duration,labels,period):
    order = np.argsort(starts, axis=1, kind="stable")
    starts = np.take_along_axis(starts, order, axis=1)
    ends = starts+np.take_along_axis(duration,order,axis=1)
    following = np.roll(starts, -1, axis=1)
    following[:,-1] += period
    gap = following-ends
    ids = labels[order]
    switch = ids!=np.roll(ids,-1,axis=1)
    # Preserve occupied time across the periodic boundary. At tied onsets
    # only the last cut can form a positive-length serial segment.
    previous = np.maximum.accumulate(ends,axis=1)
    previous = np.maximum(previous,ends.max(1,keepdims=True)-period)
    distinct = following>starts
    near = (gap>=0)&(gap<=2)
    short = following-starts<=5
    close = (following-previous<=2)&distinct
    return dict(overlap=(gap<0).mean(1), near=near.mean(1),
                switch=switch.mean(1), near_switch=(near&switch).mean(1),
                near_serialized=close.sum(1)/distinct.sum(1),
                short_onset=short.mean(1), short_switch=(short&switch).mean(1),
                no_short=(~short.any(1)).astype(float),
                short_precision=(short&switch).sum(1)/np.maximum(1,short.sum(1)),
                short_recall=(short&switch).sum(1)/np.maximum(1,switch.sum(1)))


def summarize(values):
    original = values[0]
    decoys = values[1:]
    return dict(actual=float(original), median=float(np.median(decoys)),
                q05=float(np.quantile(decoys,.05)), q95=float(np.quantile(decoys,.95)),
                as_high=int(np.sum(decoys>=original-1e-12)))


def run(draws):
    if draws<1:
        raise ValueError("Need at least one phase draw")
    summaries, all_scores, all_independent = {}, [], []
    for meeting,(a,b,labels) in sorted(read_gap().items()):
        description = meeting_stats(a,b,labels)
        rng = np.random.default_rng([SEED,meeting])
        offsets = rng.integers(0,b.max(),size=(draws+1,description["speakers"]))
        offsets[0] = 0
        null = circular(a,b,labels,offsets)
        times,duration = independent(a,b,labels,draws,np.random.default_rng([SEED,meeting,1]))
        generated = circular_stats(times,duration,labels,b.max())
        second = {k:np.r_[null[k][0],v] for k,v in generated.items()}
        description["phase"] = {k:summarize(v) for k,v in null.items()}
        description["independent"] = {k:summarize(v) for k,v in second.items()}
        all_scores.append(null)
        all_independent.append(second)
        summaries[meeting] = description
    macro = {k:summarize(np.mean([v[k] for v in all_scores],axis=0))
             for k in all_scores[0]}
    synthetic = {k:summarize(np.mean([v[k] for v in all_independent],axis=0))
                 for k in all_independent[0]}
    records = list(summaries.values())
    limits = {key:float(np.mean([r["lower_upper"][key] for r in records]))
              for key in ("min_change","max_change","overlap_beyond_one_tick")}
    variants = {name:{key:float(np.mean([r["segments"][name][key] for r in records]))
                      for key in v} for name,v in records[0]["segments"].items()}
    result = dict(source_sha256=SHA, seed=SEED, draws=draws, meetings=summaries,
                  mean_observed_change=float(np.mean([r["change"] for r in records])),
                  mean_bounds=limits, mean_segments=variants, phase_macro=macro,
                  independent_macro=synthetic,
                  empty_short_counts=[sum(int(v["no_short"].sum()) for v in group)
                                      for group in (all_scores,all_independent)],
                  limits="Meeting-weighted, conditional on annotations and one-decimal timing. "
                         "Serialization preserves occupied time and distinct starts but changes "
                         "endpoints. Overlap requires multiple voices only if sources cannot "
                         "overlap themselves. Circular nulls break synchrony and shared tempo. "
                         "Short precision is assigned zero for zero predictions. "
                         "No evidence of intent, reply semantics or independent parties.")
    DEST.parent.mkdir(parents=True, exist_ok=True)
    DEST.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf8")
    print(limits, result["mean_observed_change"])
    print("segments", {k:(round(v["events"],1),round(v["near"],3))
                       for k,v in variants.items()})
    print("circular (actual, null median)",{k:(round(v["actual"],3),round(v["median"],3))
                                               for k,v in macro.items()})
    print("independent", {k:round(v["median"],3) for k,v in synthetic.items()})


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--draws",type=int,default=999)
    run(parser.parse_args().draws)
