"""Exact check of eligible sparse switch-order contrasts and their denominators.

Run after vocal_switch_order.py. Hold run endpoints and per-label repeat counts
fixed. Collapse identical transition tables and restore exact multiplicities.
Retain Monte Carlo results for larger cells, then recompute the full correction.
"""
from collections import Counter
import hashlib
import json
import math
import numpy as np
import vocal_switch_order as s
import vocal_bin_order as v
from vocal_scan import OUT

MAX = 2000000


def count(seqs):
    return math.prod(s.FixedRuns(x).size for x in seqs)


def options(seqs,k):
    single = np.zeros((k,k),np.int32)
    total = Counter({single.tobytes():1})
    for seq in seqs:
        law = s.FixedRuns(seq)
        tables = Counter(s.edges(law.unrank(i),k).tobytes() for i in range(law.size))
        updated = Counter()
        for a, aw in total.items():
            for b, bw in tables.items():
                key = (np.frombuffer(a,"i4")+np.frombuffer(b,"i4")).tobytes()
                updated[key] += aw*bw
        total = updated
    return (np.frombuffer(b"".join(total),"i4").reshape(-1,k,k),
            np.array(list(total.values()),dtype=np.int64))


def exact(train,test,k,hold):
    a = sum(s.edges(x,k) for x in train)
    b = sum(s.edges(x,k) for x in test)
    base = s.baseline(a)
    observed = float(s.score(a,b,base))
    if hold:
        train_tables, train_weights = a[None],np.ones(1,dtype=np.int64)
    else:
        train_tables, train_weights = options(train,k)
    test_tables, test_weights = options(test,k)
    ties = wins = 0
    n = min(1024,max(1,25000//len(test_tables)))
    for off in range(0,len(train_tables),n):
        zz = s.score(train_tables[off:off+n,None],test_tables[None],base)
        weights = train_weights[off:off+n,None]*test_weights
        ties += int(weights[abs(zz-observed)<=1e-10].sum())
        wins += int(weights[zz>observed+1e-10].sum())
    denom = int(train_weights.sum())*int(test_weights.sum())
    return dict(bits=observed,ties=ties,better=wins,total=denom,
                tail=(ties+wins)/denom,
                train_tables=len(train_tables),test_tables=len(test_tables))


def run():
    path = OUT/"switch_order.json"
    report = json.loads(path.read_text())
    if report["source_sha256"] != hashlib.sha256(v.SOURCE.read_bytes()).hexdigest():
        raise ValueError("Missing source")
    source = json.loads(v.SOURCE.read_text())
    groups = {}
    for q in report["tests"]:
        k, m = q["size"],q["method"]
        if (k,m) not in groups:
            tracks = source["models"][str(k)]["tracks"]
            c, = [key for key in tracks if key.startswith("field_")]
            groups[k,m] = [v.sequences(tracks[name][m]) for name in [v.A,v.B,c]]
        a,b,c = groups[k,m]
        train,test = [(a,b),(b,a),(a+b,c)][q["direction"]]
        fixed = q["mode"]=="target_only"
        denom = count(test)*(1 if fixed else count(train))
        q.update(original_holm=q["holm"], original_tail=q["tail"])
        if denom <= MAX and all(count([x])<=100000 for x in test+([] if fixed else train)):
            val = exact(train,test,k,fixed)
            if abs(val["bits"]-q["bits_per_switch"]) > 1e-8 or val["total"]!=denom:
                raise ArithmeticError("Expected agreement with original design")
            q.update(exact=val,tail=val["tail"])
    v.adjust(report["tests"])
    print(sum("exact" in r for r in report["tests"]), "exact tests")
    for q in sorted(report["tests"],key=lambda w:w["tail"])[:2]:
        print(q)
    (OUT/"switch_exact.json").write_text(json.dumps(dict(parent=hashlib.sha256(path.read_bytes()).hexdigest(),
                                      tests=report["tests"]),indent=2,allow_nan=False)+"\n")


if __name__=="__main__":
    run()
