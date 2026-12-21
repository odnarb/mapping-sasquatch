"""Private sensitivity masks. Use after both short-replay passes, native checks,
dense spectral search and path verification. Optionally supply the separate
dense native checks. This does not modify the original queue or listening key.

All source times are half-open intervals in seconds. "Strict" excludes
overlap with known or suspected reuse. "Canonical" uses the prior queue
on the designated target clocks with its original exclusions. Copies can
still remain. Group by source session for inference.
"""
from collections import defaultdict
import json
from math import isfinite

from vocal_scan import OUT
from vocal_short_replays import read_csv

DEST = OUT/"reuse_index.json"
LAYERS = ("fixed", "partial", "dense", "path", "weak")
TOL = 1e-7


def union(spans):
    merged = []
    for a, b in sorted(spans):
        if not isfinite(a+b) or b <= a:
            raise ValueError("Positive finite spans required")
        if merged and a <= merged[-1][1]+TOL:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return merged


def intersects(a, b, spans, pad=0):
    return any(a < end+pad-TOL and b > start-pad+TOL for start,end in spans)


def disjoint(rows):
    """Maximum count for equal-weight interval packing, earliest finish first."""
    end = -float("inf")
    ret = []
    for w in sorted(rows, key=lambda v: (v["end_s"], v["start_s"])):
        if w["start_s"] >= end-TOL:
            ret.append(w["center_s"])
            end = w["end_s"]
    return ret


def native_spans(row, dense=False):
    if row["sr"] <= 0:
        raise ValueError("Invalid sample rate")
    for key in ("offsets", "partial_offsets"):
        for offset in row.get(key, []):
            for w in offset["intervals"]:
                src = (w["query_start_s"], w["query_end_s"])
                ref = tuple(w["reference_"+k+"_sample"]/row["sr"] for k in ("start","end"))
                if abs((ref[1]-ref[0])-(src[1]-src[0])) > 1/row["sr"]:
                    raise ValueError("Inconsistent native duration")
                tag = "dense" if dense else ("fixed" if key == "offsets" else "partial")
                yield row["query"], src, tag
                yield row["reference"], ref, tag


def path_spans(row):
    for path in row["paths"]:
        tag = "path" if path["summary"]["supported"] else "weak"
        src = (path["first"]-.4, path["last"]+.4)
        ref = tuple(t*path["rate"]+path["offset_s"] for t in src)
        yield row["query"], src, tag
        yield row["reference"], ref, tag


def read_sources(targets, inventory, root=OUT):
    result = defaultdict(lambda: defaultdict(list))
    seen, native, dense = set(), [], []
    for folder in [root/"native_check", root/"native_check/dense", root/"reuse_tracks"]:
        for p in sorted(folder.glob("*.json")):
            r = json.loads(p.read_text())
            a,b = r["query"], r["reference"]
            if not {a,b}.intersection(targets):
                continue
            if folder.name == "reuse_tracks":
                seen.add((a,b))
                hashes = {a:r["source_sha256"], b:r["sha256"]}
                spans = path_spans(r)
            else:
                full = folder.name == "dense"
                (dense if full else native).append([a,b])
                hashes = r["source_hashes"]
                spans = native_spans(r, full)
            if any(hashes[k] != inventory[k]["sha256"] for k in (a,b)):
                raise ValueError("Stale input "+p.name)
            for name, span, tag in spans:
                if name in targets:
                    result[name][tag].append(span)
    missing = {(a,b) for a in targets for b in inventory}-seen
    if missing or not native:
        raise ValueError(f"Incomplete: {len(missing)} missing spectral tables, {len(native)} native")
    return result, dict(spectral_pairs=len(seen), native_pairs=native, dense_pairs=dense)


def summarize(windows, layers):
    rows = [w for w in windows if w["passes_mask"]]
    for r in rows:
        if abs(r["end_s"]-r["start_s"]-.8) > TOL:
            raise ValueError("Expected a complete 800 ms window")
    sources = {tag:union(layers.get(tag, [])) for tag in LAYERS}
    def keep(exclusions, pad=0):
        spans = union([w for tag in exclusions for w in sources[tag]])
        live = [w for w in rows if not intersects(w["start_s"], w["end_s"], spans, pad)]
        packed = disjoint(live)
        support = union([(w["start_s"], w["end_s"]) for w in live])
        return dict(count=len(live), centers=[w["center_s"] for w in live],
                    nonoverlap=len(packed), packed=packed,
                    seconds_covered=round(sum(b-a for a,b in support), 5),
                    excluded_support_s=round(sum(b-a for a,b in spans), 5))
    return dict(spans=sources, canonical=keep([]), fixed=keep(["fixed"]),
                native=keep(LAYERS[:3]), strict=keep(LAYERS[:4]),
                sensitivity=keep(LAYERS, .05))


def run():
    inventory = {r["id"]: r for r in read_csv(OUT/"inventory.csv")}
    tracks = json.loads((OUT/"segments/queue_audit.json").read_text())["field"]["tracks"]
    source, provenance = read_sources(tracks, inventory)
    data = {k:summarize(v["windows"], source[k]) for k,v in tracks.items()}
    variants = ["canonical", "fixed", "native", "strict", "sensitivity"]
    for name, row in data.items():
        print(name, " ".join(f"{k} {row[k]['count']}/{row[k]['nonoverlap']}" for k in variants))
    totals = {k:{key:round(sum(v[k][key] for v in data.values()), 5)
                 for key in ("count", "nonoverlap", "seconds_covered")} for k in variants}
    obj = dict(coverage=provenance, tracks=data, totals=totals,
               hashes={k:inventory[k]["sha256"] for k in tracks})
    print(totals)
    DEST.write_text(json.dumps(obj, indent=2, allow_nan=False)+"\n")
    return obj


if __name__ == "__main__":
    run()
