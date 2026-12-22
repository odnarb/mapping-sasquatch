"""Rerun env2 after changing the origin of the 10 ms detector grid.

A deterministic post hoc stability check for vocal_switch_skeptic.py.
Keep the same audio, channels, spectral bins and physical exclusion times.
Moving the grid changes the measured frames and redetects the peaks.
The 100 cells are sensitivity views of the same two tracks. None are
independent recordings. Run after vocal_acoustic_bins.py.
"""
from hashlib import sha256
import json

import numpy as np
import vocal_acoustic_bins as bins
from vocal_scan import SR, OUT, HOP
import vocal_switch_skeptic as audit

DEST = OUT/"switch_phase.json"
ANCHORS = (63.755,160.795)


def detect(audio,origin_ms,centers,gate,spans):
    skip = round(SR*origin_ms/1000)
    if not 0<=skip<HOP:
        raise ValueError("Expected one grid period")
    db,power = bins.envelopes(audio[skip:])
    ix = np.array([i for i,_ in bins.candidates(db["mid"],2)],int)
    times = (ix*HOP+bins.WIN//2+skip)/SR
    return bins.assign(times,bins.hellinger(power[ix]),centers,gate,spans,len(audio)/SR)


def signature(rows):
    return [(e["run"],e["bin"],round(e["time"]*SR),e["within"]) for e in rows]


def changes(orig,other,anchor):
    x = [a["time"] for a in orig]
    y = [a["time"] for a in other]
    # Peak spacing >=80 ms makes the 20 ms window unambiguous both ways.
    i,j = np.nonzero(abs(np.subtract.outer(x,y))<=.02+1e-10)
    if len(set(i))!=len(i) or len(set(j))!=len(j):
        raise ValueError("Ambiguous peak match")
    closest = [e for e in other if abs(e["time"]-anchor)<=.02+1e-10]
    return dict(events=len(y),lost=len(x)-len(i),added=len(y)-len(i),
                changed=sum(int(orig[a]["bin"]!=other[b]["bin"]) for a,b in zip(i,j)),
                anchor=closest[0] if closest else None)


def compare(train,test):
    x,a = train
    y,b = test
    overlap,cost = audit.ratios(x,audit.baseline(x[0]))
    score = (overlap-cost).reshape(len(x),-1) @ y.reshape(len(y),-1).T/y[0].sum()
    return audit.rank(score,a[:,None]*b)


def describe(cells):
    gain = np.array([r["value"] for r in cells])
    tail = np.array([r["tail"] for r in cells])
    return dict(cells=len(cells), gain_range=[float(gain.min()),float(gain.max())],
                median_gain=float(np.median(gain)), positive=int((gain>0).sum()),
                tail_range=[float(tail.min()),float(tail.max())],
                median_tail=float(np.median(tail)), under_05=int((tail<=.05).sum()),
                under_original_first_cutoff=int((tail<=.05/54).sum()),
                positive_under_cutoff=int(((tail<=.05/54)&(gain>0)).sum()))


def run():
    raw = json.loads(bins.DEST.read_text())
    model = raw["models"][str(audit.K)]
    inv = {r["id"]:r for r in bins.read_csv(OUT/"inventory.csv")}
    report = dict(bins_sha256=sha256(bins.DEST.read_bytes()).hexdigest(),
                  caution="Post hoc. 10 offsets of one 10 ms hop in 1 ms steps. "
                          "Selected after seeing this detector and the nominal origin. "
                          "Rows and columns reuse waveforms. Tails unadjusted.",
                  events={},cells=[])
    sources = []
    for name,t in zip(audit.TRACKS,ANCHORS):
        info = inv[name]
        y = bins.load_audio(info,int(info["selected_channel"]))
        reference = model["tracks"][name]["env2"]
        report["events"][name] = []
        supports = []
        for shift in range(10):
            new = detect(y,shift,np.asarray(model["centers"]),model["gate2"],raw["spans"][name])
            if shift==0 and signature(reference)!=signature(new):
                raise ArithmeticError("Failed unshifted replication")
            run = audit.groups(new)
            support = audit.supports(run)
            item = changes(reference,new,t)
            item.update(origin_ms=shift,switches=int(support[0][0].sum()),tables=len(support[0]),
                        orders=int(support[1].sum()))
            report["events"][name].append(item)
            supports.append(support)
        sources.append(supports)
    for i,train in enumerate(sources[0]):
        for j,test in enumerate(sources[1]):
            cell = compare(train,test)
            cell.update(train_ms=i,test_ms=j)
            report["cells"].append(cell)
    report["all"] = describe(report["cells"])
    report["common"] = describe([r for r in report["cells"] if r["train_ms"]==r["test_ms"]])
    return report


if __name__=="__main__":
    data = run()
    DEST.parent.mkdir(exist_ok=True,parents=True)
    DEST.write_text(json.dumps(data,indent=2,allow_nan=False)+"\n",encoding="utf8")
    print(data["all"])
    print(data["common"])
    for name,items in data["events"].items():
        print(name,[(x["events"],x["tables"],x["anchor"]["bin"] if x["anchor"] else None)
                    for x in items])
