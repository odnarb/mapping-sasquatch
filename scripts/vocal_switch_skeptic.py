"""Post-selection audit of the 8-bin env2 switch result, Sierra T5 to T9.

Run after vocal_switch_exact.py and vocal_acoustic_bins.py. Reuses the
private input recordings for frame-shift sensitivity. No blind data.
No new confirmatory family. Do not report the shortest tail as a new test.
"""
from collections import Counter
from functools import lru_cache
from hashlib import sha256
from itertools import groupby
import json

import numpy as np
import vocal_acoustic_bins as bins
import vocal_switch_order as frozen
from vocal_scan import OUT, SR

SOURCE = OUT/"switch_exact.json"
DEST = OUT/"switch_skeptic.json"
TRACKS = frozen.source.A, frozen.source.B
K = 8
EPS = 1e-10


def collapse(x):
    return tuple(int(v) for v,_ in groupby(x))


def durations(x):
    return tuple(len(list(g)) for _,g in groupby(x))


def table(seq):
    t = np.zeros((K,K),np.int16)
    for i,j in zip(seq,seq[1:]):
        if i!=j:
            t[i,j] += 1
    return t


def legal(seq,keep_sizes=False):
    """Enumerate interior label multisets directly, for small supports."""
    runs = collapse(seq)
    if len(runs)<3:
        yield runs
        return
    lengths = durations(seq)
    count = Counter(runs[1:-1])
    def visit(p):
        if len(p)==len(runs)-1:
            if p[-1]==runs[-1]:
                return
            order = p+(runs[-1],)
            if keep_sizes:
                totals = Counter()
                for value,n in zip(order,lengths):
                    totals[value] += n
                if totals!=Counter(seq):
                    return
            yield order
            return
        for symbol in count:
            if count[symbol] and symbol!=p[-1]:
                count[symbol] -= 1
                yield from visit(p+(symbol,))
                count[symbol] += 1
    yield from visit(runs[:1])


@lru_cache(maxsize=512)
def local(seq,sizes):
    return Counter(table(x).tobytes() for x in legal(seq,sizes))


def supports(seqs,sizes=False):
    hist = Counter({np.zeros((K,K),np.int16).tobytes():1})
    for seq in seqs:
        options = local(tuple(seq),sizes)
        more = Counter()
        for a,na in hist.items():
            x = np.frombuffer(a,np.int16)
            for b,nb in options.items():
                key = (x+np.frombuffer(b,np.int16)).tobytes()
                more[key] += na*nb
        hist = more
    mats = np.frombuffer(b"".join(hist),np.int16).reshape(-1,K,K)
    target = sum(map(table,seqs))
    at, = np.flatnonzero((mats==target).all(axis=(1,2)))
    order = np.roll(np.arange(len(mats)),-at)
    return mats[order].astype(float),np.array(list(hist.values()),np.int64)[order]


def baseline(train):
    """Newton fit of a common choice distribution excluding the current state."""
    x = train.sum(0)+.5
    n = np.r_[train.sum(1),K*.5]
    available = np.vstack([1.-np.eye(K),np.ones(K)])
    theta = np.log(x/x[-1])
    for _ in range(60):
        p = np.exp(theta-theta.max())*available
        p /= p.sum(1,keepdims=True)
        mean = n @ p
        h = np.diag(mean)-(p.T*n)@p
        if abs(mean-x).max()<1e-10:
            return p[:-1]
        theta[:-1] += np.linalg.solve(h[:-1,:-1],(x-mean)[:-1])
    raise ArithmeticError("Choice fit failed")


def ratios(train,base):
    # Under fixed endpoints the row penalties are identical for every draw.
    # Thus rank measures mass on overlapping switches. Score also pays the
    # row penalties. A top rank can coexist with negative predictive gain.
    overlap = np.log2(1+train/(4*base+np.eye(K)))
    penalty = np.log2(1+train.sum(-1,keepdims=True)/4)
    return overlap,penalty


def rank(values,weights):
    if values.shape!=weights.shape or weights[0,0]<1:
        raise ValueError("Expected observed configuration first")
    observed = values[0,0]
    above = int(weights[values>observed+EPS].sum())
    same = int(weights[abs(values-observed)<=EPS].sum())
    n = int(weights.sum())
    return dict(value=float(observed),better=above,ties=same,total=n,tail=(same+above)/n)


def constraints(x):
    i,j = np.indices((K,K))
    pairs = x+x.swapaxes(1,2)
    return {
        "undirected":(pairs==pairs[0]).all((1,2)),
        "most_common_pair":pairs[:,0,1]==pairs[0,0,1],
        "adjacent_bin_count":x[:,abs(i-j)==1].sum(1)==x[0,abs(i-j)==1].sum(),
        "ordinal_distance":((x-x[0])*abs(i-j)).sum((1,2))==0,
    }


def evaluate(train,test,detailed=False,sizes=False):
    h,w = supports(train,sizes)
    y,u = supports(test,sizes)
    base = baseline(h[0])
    reward,cost = ratios(h,base)
    n = y[0].sum()
    bits = (reward-cost).reshape(len(h),-1) @ y.reshape(len(y),-1).T/n
    weights = w[:,None]*u
    result = rank(bits,weights)
    result.update(tables=[len(h),len(y)],switches=[int(h[0].sum()),int(n)])
    if detailed:
        a,b = constraints(h),constraints(y)
        observed = (reward[0]-cost[0])*y[0]/n
        mean = np.average(reward-cost,axis=0,weights=w)*np.average(y,axis=0,weights=u)/n
        # Remove the fixed total row penalty for this decomposition. The
        # allocation of penalty across cells is arbitrary; the sum is fixed.
        excess = (reward[0]*y[0]-np.average(reward,axis=0,weights=w)*
                  np.average(y,axis=0,weights=u))/n
        result["cells"] = dict(train=h[0].tolist(),test=y[0].tolist(),
                               bits=observed.tolist(),reward_vs_null_mean=excess.tolist())
        result.update(reward=float((reward[0]*y[0]).sum()/n),
                      penalty=float((cost[0]*y[0]).sum()/n),
                      mean_bits=float(mean.sum()),
                      conditioned={k:rank(bits,weights*a[k][:,None]*b[k]) for k in a},
                      copied_switches=rank((h>0).reshape(len(h),-1) @ y.reshape(len(y),-1).T,weights),
                      cross_product=rank(h.reshape(len(h),-1) @ y.reshape(len(y),-1).T,weights))
    return result


def groups(events,exclude=(),gated=False):
    """Split on any removed item, never concatenate across a hole."""
    out,prev = [],None
    for row in events:
        t = row["time"]
        if (gated and not row["within"]) or any(
                t-.1<b-1e-7 and t+.1>a+1e-7 for a,b in exclude):
            prev = None
            continue
        if row["run"]!=prev:
            out.append([])
        out[-1].append(row["bin"])
        prev = row["run"]
    return [tuple(x) for x in out if len(x)>1]


def frame_labels(audio,events,centers,shift):
    """Move the 30 ms spectral window only. Keep selected event times fixed."""
    positions = np.rint(np.array([e["time"] for e in events])*SR-240).astype(int)
    positions += int(shift*SR/1000)
    if min(positions)<0 or max(positions)+480>len(audio):
        raise ValueError("Window off recording")
    frames = np.lib.stride_tricks.sliding_window_view(audio,480)[positions]
    mag = np.abs(np.fft.rfft((frames-frames.mean(1,keepdims=True))*np.hanning(480)))**2
    hz = np.fft.rfftfreq(480,1/SR)
    edges = np.geomspace(200,4000,13)
    bands = np.stack([(hz>=x)&(hz<y) for x,y in zip(edges,edges[1:])])
    power = mag @ bands.T
    x = np.sqrt(power/np.maximum(power.sum(1,keepdims=True),1e-30))
    return np.linalg.norm(x[:,None,:]-centers,axis=2).argmin(axis=1)


def sampled(train,test,seed=8002,draws=19999):
    """For a large alternative-channel sensitivity only, use the frozen sampler."""
    a = frozen.Sample(train,K,seed)
    b = frozen.Sample(test,K,seed+1)
    p = baseline(a.observed)
    orig = float(frozen.score(a.observed,b.observed,p))
    more = same = 0
    for i in range(0,draws,1000):
        n = min(draws-i,1000)
        bits = frozen.score(a.draw(n),b.draw(n),p)
        more += int((bits>orig+EPS).sum())
        same += int((abs(bits-orig)<=EPS).sum())
    return dict(value=orig,better=more,ties=same,draws=draws,seed=seed,
                tail=(more+same+1)/(draws+1))


def shifted_events(events,centers):
    inv = {row["id"]:row for row in bins.read_csv(OUT/"inventory.csv")}
    checks = {}
    single = {}
    for alt in (False,True):
        audio = []
        for name in TRACKS:
            info = inv[name]
            audio.append(bins.load_audio(info,int(info["selected_channel"])^int(alt)))
        for offset in ((0,) if alt else (0,-5,5,-10,10,-20,20)):
            seqs,changed = [],[]
            for j,(x,rows) in enumerate(zip(audio,events)):
                labels = frame_labels(x,rows,centers,offset)
                changed.append(int(np.sum(labels!=[e["bin"] for e in rows])))
                seqs.append(groups([dict(e,bin=int(v)) for e,v in zip(rows,labels)]))
                if abs(offset)==5:
                    for i,(e,num) in enumerate(zip(rows,labels)):
                        if e["bin"]==num:
                            continue
                        key = j,i,int(num)
                        if key not in single:
                            edited = list(rows)
                            edited[i] = dict(e,bin=int(num))
                            case = [groups(v) for v in events]
                            case[j] = groups(edited)
                            single[key] = dict(track=TRACKS[j],time=e["time"],before=e["bin"],
                                               after=int(num),offsets=[],**evaluate(*case))
                        single[key]["offsets"].append(offset)
            if not alt and not offset and any(changed):
                raise ValueError("Original bins did not reproduce")
            ans = sampled(*seqs) if alt else evaluate(*seqs)
            ans["relabeled"] = changed
            checks["alternate" if alt else str(offset)] = ans
    return checks,list(single.values())


def audit():
    parent = json.loads(SOURCE.read_text())
    initial = json.loads((OUT/"switch_order.json").read_text())
    raw = json.loads(bins.DEST.read_text())
    queue = json.loads(bins.QUEUE.read_text())
    if (sha256((OUT/"switch_order.json").read_bytes()).hexdigest()!=parent["parent"]
        or sha256(bins.DEST.read_bytes()).hexdigest()!=initial["source_sha256"]
        or sha256(bins.QUEUE.read_bytes()).hexdigest()!=raw["queue_hash"]):
        raise ValueError("Stale inputs")
    data = raw["models"][str(K)]
    events = [data["tracks"][name]["env2"] for name in TRACKS]
    seqs = [groups(rows) for rows in events]
    observed = evaluate(*seqs,detailed=True)
    winner, = [r for r in parent["tests"] if r["size"]==8 and r["method"]=="env2"
               and r["mode"]=="both" and r["direction"]==0]
    if (abs(observed["value"]-winner["bits_per_switch"])>1e-8 or
            any(observed[k]!=winner["exact"][k] for k in ("better","ties","total"))):
        raise ArithmeticError("Exact result disagrees")
    result = dict(parent_sha256=sha256(SOURCE.read_bytes()).hexdigest(),
                  tracks=TRACKS,method="env2",size=K,original=observed,
                  fixed_size_profile=evaluate(*seqs,sizes=True),
                  mask={},deletions=[],movable=[],
                  limits="Post hoc. Labels are instantaneous spectral bins. "
                         "Shifts move only the measuring frame. The alternate channel "
                         "is another view of these events, not independent validation. "
                         "Tails are unadjusted.")
    for weak,gate in ((True,False),(False,True),(True,True)):
        x = [groups(rows,queue["tracks"][name]["spans"]["weak"] if weak else (),gate)
             for rows,name in zip(events,TRACKS)]
        label = "+".join(v for v,f in zip(("weak","gate"),(weak,gate)) if f)
        result["mask"][label] = evaluate(*x)
    for j,rows in enumerate(events):
        blocks = [list(g) for _,g in groupby(rows,key=lambda r:r["run"])]
        for i,b in enumerate(x for x in blocks if len(x)>1):
            removed = [list(x) for x in seqs]
            seq = removed[j].pop(i)
            record = dict(track=TRACKS[j],run=b[0]["run"],begin=b[0]["time"],end=b[-1]["time"])
            n = len(local(seq,False))
            if n>1:
                result["movable"].append(dict(record,tables=n,labels=seq))
            result["deletions"].append(dict(record,**evaluate(*removed)))
    result["frames"],result["single_changes"] = shifted_events(events,np.array(data["centers"]))
    return result


if __name__=="__main__":
    report = audit()
    DEST.parent.mkdir(parents=True,exist_ok=True)
    DEST.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf8")
    print("Fixed lengths",report["fixed_size_profile"])
    print("Conditioning",report["original"]["conditioned"])
    print("Remove",len(report["deletions"]),max(report["deletions"],key=lambda x:x["tail"]))
    for k,r in report["frames"].items():
        print("Frames",k,r["relabeled"],r["value"],r["tail"])
