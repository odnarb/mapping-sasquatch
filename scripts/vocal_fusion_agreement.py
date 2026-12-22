"""Check whether locked timing estimates survive a channel change or edit.

Run after vocal_field_fusion.py and vocal_fusion_controls.py. Use separate
unrelated L2-ARCTIC and ESC-50 takes as negative timeline controls. Keep
outputs private, following the credits and licenses in those scripts.

Agreement on releases selected for waveform correspondence is an engineering
check. Neither matching channels nor matching edits are independent samples.
Shifts retain event density and most intervals, but are not inferential tests.
"""
from collections import defaultdict
import json

import numpy as np

import vocal_field_fusion as field
from vocal_field_fusion import f, a
from vocal_phrase_transfer import animal_files

REPORT = field.DEST/"agreement.json"
N = 199
SEED = 821401
METHODS = ("energy","combined")


def close(x,y,tol=.03):
    """For each y, identify a nearby x. x spacing ensures uniqueness."""
    if x.ndim!=1 or (np.diff(x)<=2*tol+2e-7).any():
        raise ValueError("Ambiguous timing")
    i = np.searchsorted(x,y-tol-1e-7)
    return np.where(np.r_[x,np.inf][i] <= y+tol+1e-7,i,len(x))


def shifted(x,y,offsets,duration,tol=.03):
    """Wrapping may make two references near one source. Count it once."""
    targets = close(x,(y[None,:]+offsets[:,None]) % duration,tol)
    flags = np.zeros((len(offsets),len(x)+1),bool)
    flags[np.arange(len(offsets))[:,None],targets] = True
    return flags[:,:-1].sum(1)


def crop(events,name,lo,hi,s=1.,t=0.):
    if hi-lo<.4 or not .95<s<1.05:
        raise ValueError("Unexpected passage or clock scale")
    x = np.asarray(events[name])
    supported = close(np.asarray(events["energy"]),x) < len(events["energy"])
    x = (x-t)/s
    keep = (x>=lo)&(x<hi)
    return x[keep]-lo,supported[keep]


def unit(left,right,w,tag):
    """Rotate by the identical offsets for both detectors and all ablations."""
    lo,hi,s,t = (w[k] for k in ("lo","hi","s","t"))
    seconds = hi-lo
    rng = np.random.default_rng([SEED,tag])
    offsets = rng.uniform(.15,seconds-.15,N)
    output = {}
    for name in METHODS:
        x,u = crop(left,name,lo,hi)
        y,v = crop(right,name,lo,hi,s,t)
        i,j = a.pair(x,y)
        errors = abs(x[i]-y[j])
        output[name] = dict(source=len(x),ref=len(y),pairs=len(i),
                            close=int((errors<=.0100001).sum()),
                            energy_supported_source=int(u.sum()),energy_supported_ref=int(v.sum()),
                            both=int((u[i]&v[j]).sum()),neither=int((~u[i]&~v[j]).sum()),
                            source_only=int((u[i]&~v[j]).sum()),ref_only=int((~u[i]&v[j]).sum()),
                            shifts=shifted(x,y,offsets,seconds))
    return dict(seconds=seconds,values=output)


def pool(items):
    report = dict(blocks=len(items),seconds=sum(r["seconds"] for r in items))
    if not items:
        raise ValueError("Need at least one passage")
    nulls = {}
    for name in METHODS:
        rows = [r["values"][name] for r in items]
        x = {k:sum(r[k] for r in rows) for k in rows[0]}
        denom = x["source"]+x["ref"]
        null = x.pop("shifts")
        report[name] = x
        if denom:
            nulls[name] = 2*null/denom
            x.update(f1=2*x["pairs"]/denom, f1_10ms=2*x["close"]/denom,
                     median_shift=float(np.median(nulls[name])),
                     largest_shift=float(np.max(nulls[name])),
                     excess=float(2*x["pairs"]/denom-np.median(nulls[name])))
        else:
            x["f1"] = None
    if len(nulls)==2:
        delta = report["combined"]["f1"]-report["energy"]["f1"]
        report["paired_delta"] = dict(raw=delta,minus_median_shift=float(
            delta-np.median(nulls["combined"]-nulls["energy"])))
    return report


def whole(left,right,seconds,tag):
    return unit(left,right,dict(lo=0.,hi=seconds,s=1.,t=0.),tag)


def negatives():
    saved = json.loads((f.OUT/"predictions.json").read_text(encoding="utf8"))
    seal = saved.pop("seal")
    inventory = f.inventory()
    if (seal!=f.digest(saved) or saved["lock"]!=field.LOCK
            or f.digest(inventory)!=saved["inventory"]):
        raise ValueError("Stale timing controls")
    events = saved["detections"]["original"]
    cohorts = {}
    for mode,step in (("different_prompt",1),("same_prompt",0)):
        pieces = []
        for i,speaker in enumerate(f.VOICES[:6]):
            for j,prompt in enumerate(f.TEXTS):
                left = speaker+"/"+prompt
                right = f.VOICES[i+6]+"/"+f.TEXTS[(j+step)%6]
                duration = min(float(inventory[k]["duration_s"]) for k in (left,right))
                pieces.append(whole(events[left],events[right],duration,1000+len(pieces)))
        cohorts[mode] = pool(pieces)
    animals = defaultdict(list)
    seen = set()
    model = field.locked()
    for info,path in animal_files():
        if info["cohort"]!="esc50":
            continue
        x = f.r.decode(path)
        if info["source"] in seen or len(x)!=5*field.SR:
            raise ValueError("Expected distinct five-second animal clips")
        seen.add(info["source"])
        animals[info["category"]].append((info["source"],field.peaks(x,model)))
    if len(animals)!=6 or any(len(v)!=5 for v in animals.values()):
        raise ValueError("Missing animal controls")
    clips = [v for k in sorted(animals) for _,v in sorted(animals[k])]
    cohorts["animal"] = pool([whole(clips[i],clips[i+1],5.,2000+i)
                               for i in range(0,len(clips),2)])
    return cohorts


def releases(blocks,events):
    reference = json.loads(a.DEST.read_text())["counts"]
    report = {}
    for family in (a.FIXED,a.WARP):
        subset = [(i,b) for i,b in enumerate(blocks) if b["a"]==family]
        names = sorted({b["b"] for _,b in subset})
        for side in (0,1):
            pieces = [(b["b"],unit(events[family][0],events[b["b"]][side],b,i))
                      for i,b in subset]
            name = family+("_alt" if side else "_primary")
            stats = pool([v for _,v in pieces])
            old = reference[name]["env4"]
            if any(stats["energy"][k]!=old[k] for k in ("source","ref","pairs","close")):
                raise ValueError("Previous energy result did not reproduce")
            stats["by_release"] = {k:pool([v for n,v in pieces if n==k]) for k in names}
            stats["omit_release"] = {k:pool([v for n,v in pieces if n!=k]) for k in names}
            report[name] = stats
    return report


def run():
    inv,blocks,events,seal = field.read_cache()
    report = dict(seal=seal,seed=SEED,rotations=N,guard_s=.15,
                  releases=releases(blocks,events),stereo={},counts={},negative=negatives(),
                  limits="Shared waveform and selected channels. Fixed alignments, no re-fitting. "
                         "One interior random shift per passage per draw. F1 is agreement, not "
                         "accuracy. Animal and speech controls share no recording across paired "
                         "sides. Same- and different-prompt comparisons reuse the same speech.")
    single, = [k for k,r in inv.items() if r["role"]=="field"]
    for i,(key,row) in enumerate(inv.items()):
        if row["role"] not in ("field","target"):
            continue
        channels = events[key]
        counts = []
        for v in channels:
            x,u = crop(v,"combined",0.,float(row["seconds"]))
            counts.append(dict(energy=len(v["energy"]),combined=len(x),
                               energy_supported=int(u.sum())))
        report["counts"][key] = counts
        if len(channels)>1:
            report["stereo"][key] = pool([whole(*channels,float(row["seconds"]),400+i)])
            duration = min(float(inv[single]["seconds"]),float(row["seconds"]))
            report["negative"][key+"_unmapped"] = pool(
                [whole(channels[0],events[single][0],duration,600+i)])
    field.write_once(REPORT,report)
    return report


if __name__=="__main__":
    result = run()
    for group in ("stereo","releases","negative"):
        for k,panel in result[group].items():
            print(group,k,[(round(panel[m]["f1"],4),round(panel[m]["median_shift"],4))
                           for m in METHODS])
