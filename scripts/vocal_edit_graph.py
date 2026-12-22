"""Compare old and dense release-reuse screens. Private coverage, not provenance.

Counts per-file unions, never addition of overlapping hits. The same event may
occur in multiple different files or within one file. No inference of direction,
unique recording minutes or independent field sessions from these calculations.
"""
from collections import defaultdict
import csv
from itertools import combinations_with_replacement
import json
from pathlib import Path

from vocal_scan import OUT
from vocal_reuse_index import union


def span_length(spans):
    return round(sum(b-a for a,b in union(spans)),6)


def coverage(old, new, core):
    before, after = span_length(old), span_length(new)
    either = span_length(old+new)
    return dict(prior=before, supported=after, combined=either,
                added=round(either-before,6), prior_only=round(either-after,6),
                high_correlation=span_length(core),
                core_added=round(span_length(old+core)-before,6))


def core_blocks(path, *, cutoff=.80, gap=.20, length=5):
    """Runs of consecutive 100 ms checks, with conservative displaced controls.

    Uses the nominal projection, like the broad path. Fitted lag at a specific
    block can differ by 30 ms. These thresholds are sensitivity choices.
    """
    passed = []
    for row in path["waveform"]:
        off = [abs(s) for s in row["shifts"].values()]
        r = abs(row["raw_r"])
        if (len(off) >= 2 and r >= cutoff and r-max(off) >= gap):
            passed.append((row["start_s"],row["start_s"]+.1))
    return [(a,b) for a,b in union(passed) if b-a >= .1*length-1e-7]


def graphs(inventory, history, searches):
    lookup = {Path(r["path"]).as_posix(): k for k,r in inventory.items()}
    pairs = defaultdict(lambda:dict(legacy=[], supported=[], rejected=[]))
    span = defaultdict(lambda:defaultdict(list))
    def add(a,b,kind,start,end):
        clipped = (max(0.,start), min(float(inventory[a]["seconds"]), end))
        if clipped[1] <= clipped[0]:
            raise ValueError("Mapped outside clock")
        span[a,b][kind].append(clipped)
    for row in history:
        a,b = [lookup[Path(row["file_"+k]).as_posix().removeprefix("data/references/")] for k in "ab"]
        key = tuple(sorted((a,b)))
        pairs[key]["legacy"].append(row["method"])
        for name,other,k in [(a,b,"a"),(b,a,"b")]:
            add(name,other,"prior",float(row[k+"_start_s"]),float(row[k+"_end_s"]))
    visited = set()
    routes = []
    for r in searches:
        a,b = r["query"],r["reference"]
        if (a,b) in visited:
            raise ValueError("Repeated directional search")
        visited.add((a,b))
        if (inventory[a]["sha256"],inventory[b]["sha256"]) != (r["source_sha256"],r["sha256"]):
            raise ValueError("Stale file")
        key = tuple(sorted((a,b)))
        pairs[key]
        for x in r["paths"]:
            if not x["summary"]["supported"]:
                pairs[key]["rejected"].append(x["n"])
                continue
            core = core_blocks(x)
            pairs[key]["supported"].append(x["n"])
            left,right = x["first"]-.4, x["last"]+.4
            rate, origin = x["rate"], x["offset_s"]
            calc = lambda t: t*rate+origin
            for kind, ranges in [("supported",[(left,right)]), ("core",core)]:
                for s,e in ranges:
                    add(a,b,kind,s,e)
                    add(b,a,kind,calc(s),calc(e))
            routes.append(dict(a=a,b=b,begin=left,end=right,rate=rate,offset=origin,
                               core=core,n=x["n"],median=x["summary"]["median_abs"],
                               displaced=x["summary"]["off_median_abs"]))
    required = set(combinations_with_replacement(sorted(inventory),2))
    if {tuple(sorted(p)) for p in visited} != required:
        raise ValueError("Missing comparisons")
    def stats(keys):
        items = {tag:[p for k in keys for p in span[k][tag]] for tag in ("prior","supported","core")}
        return coverage(items["prior"],items["supported"],items["core"])
    profile = {}
    for a in sorted(inventory):
        profile[a] = dict(seconds=float(inventory[a]["seconds"]),
                          self_only=stats([(a,a)]),
                          cross=stats([(a,k) for k in inventory if a != k]),
                          combined=stats([(a,k) for k in inventory]))
    edges = []
    for (a,b),v in sorted(pairs.items()):
        if v["legacy"] or v["supported"]:
            edges.append(dict(a=a,b=b,aclock=stats([(a,b)]), bclock=stats([(b,a)]),
                              prior_rows=len(v["legacy"]), runs=len(v["supported"])))
    return dict(unordered=len(required), scans=len(visited), supported=len(routes),
                rejected=sum(len(v["rejected"]) for v in pairs.values()),
                edges=edges, clocks=profile, routes=routes,
                units="Seconds per release clock. Dense projection includes an 800 ms window. High-correlation runs use consecutive blocks. Self and cross can overlap.")


def run():
    with (OUT/"inventory.csv").open(encoding="utf-8-sig") as f:
        inv = {r["id"]:r for r in csv.DictReader(f)}
    with (OUT/"overlap.csv").open(encoding="utf-8-sig") as f:
        previous = list(csv.DictReader(f))
    src = (json.loads(p.read_text()) for p in sorted((OUT/"reuse_tracks").glob("*.json")))
    obj = graphs(inv, previous, src)
    print({k:obj[k] for k in ("scans","unordered","supported","rejected")})
    for e in obj["edges"]:
        print(e["a"],e["b"],e["prior_rows"],e["runs"],
              *(round(e["aclock"][k],2) for k in ("prior","supported","high_correlation")))
    (OUT/"edit_graph.json").write_text(json.dumps(obj,indent=2,allow_nan=False)+"\n")


if __name__ == "__main__":
    run()
