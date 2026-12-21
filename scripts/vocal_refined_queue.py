"""Additional sensitivity pass for short same-track repeats, preserving prior index."""
import hashlib
import json

from vocal_scan import OUT
from vocal_reuse_index import DEST as INDEX, native_spans, summarize

DEST = OUT/"refined_queue.json"


def refine(windows, original, self_record):
    if self_record["query"] != self_record["reference"]:
        raise ValueError("Expected a self-comparison")
    layers = {k:list(v) for k,v in original["spans"].items()}
    for _,span,_ in native_spans(self_record):
        layers["partial"].append(list(span))
    result = summarize(windows, layers)
    before = set(original["strict"]["centers"])
    after = set(result["strict"]["centers"])
    if after-before:
        raise ValueError("Newly accepted center")
    result["removed"] = sorted(before-after)
    return result


def run():
    obj = json.loads(INDEX.read_text())
    obj["parent_sha256"] = hashlib.sha256(INDEX.read_bytes()).hexdigest()
    windows = json.loads((OUT/"segments/queue_audit.json").read_text())["field"]["tracks"]
    for k in ("v2_05_mp3","v2_09_mp3"):
        src = OUT/"native_check"/"self"/(k+".json")
        record = json.loads(src.read_text())
        if record["query"] != k or record["source_hashes"][k] != obj["hashes"][k]:
            raise ValueError("Source hash mismatch")
        obj["tracks"][k] = refine(windows[k]["windows"],obj["tracks"][k],record)
    for key,row in obj["totals"].items():
        for measure in row:
            row[measure] = round(sum(track[key][measure] for track in obj["tracks"].values()),5)
    obj["coverage"]["self"] = ["v2_05_mp3","v2_09_mp3"]
    print("strict",obj["totals"]["strict"])
    for name,w in obj["tracks"].items():
        print(name,w.get("removed",[]),w["strict"]["count"],w["strict"]["nonoverlap"])
    DEST.write_text(json.dumps(obj, indent=2, allow_nan=False)+"\n")
    return obj


if __name__ == "__main__":
    run()
