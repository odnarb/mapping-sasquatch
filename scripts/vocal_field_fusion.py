"""Apply the immutable human-control timing detector to full release channels.

Run python -B scripts/vocal_field_fusion.py after vocal_anchor_fusion.py,
vocal_release_agreement.py and vocal_scan.py. Keep the resulting local cache
private. The two longest tracks require several GB of RAM. No listener
file, response or key is needed. No queue, exclusion or alignment is changed.
A peak estimate is not evidence of speech or the identity of a vocalizer.
"""
import json
import hashlib

import numpy as np

import vocal_anchor_fusion as f
import vocal_release_agreement as a
from vocal_scan import OUT, SR
from vocal_short_replays import load_audio, read_csv

DEST = OUT/"field_fusion"
CACHE = DEST/"events.json"
LOCK = "98b94e4d4a580129fff627a7ebd8bdf0866de3ab0eb32f6207506fa71e31c7d1"


def locked():
    data = f.load_lock()
    if data["lock"] != LOCK:
        raise ValueError("Unexpected training run")
    return data["models"]["combined"]


def write_once(path, data):
    text = json.dumps(data,indent=2,allow_nan=False)+"\n"
    if path.exists():
        if path.read_text(encoding="utf8") != text:
            raise ValueError("Preserve previous outputs before creating a new run")
        return
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("x",encoding="utf8") as stream:
        stream.write(text)


def inputs():
    inv = {r["id"]:r for r in read_csv(OUT/"inventory.csv")}
    blocks = a.distinct(list(a.blocks(inv)))
    agreed = json.loads(a.DEST.read_text(encoding="utf8"))
    if not blocks or agreed["blocks"] != blocks:
        raise ValueError("Release alignment changed")
    sources = {r[k] for r in blocks for k in ("a","b")}
    sources.update(name for name,r in inv.items() if r["role"] in ("target","field"))
    selected = {k:inv[k] for k in sorted(sources)}
    return selected,blocks,dict(inventory=f.digest(selected),blocks=f.digest(blocks),
                                detector=LOCK,agreement=hashlib.sha256(a.DEST.read_bytes()).hexdigest())


def peaks(x, model):
    events,t,z = f.features(np.asarray(x,dtype=float))
    events["combined"] = sorted(time for value,time in f.ranking(t,z,model)
                                if value>=model["cutoff"])
    return events


def read_cache():
    locked()
    inv,blocks,identity = inputs()
    data = json.loads(CACHE.read_text(encoding="utf8"))
    seal = data.pop("seal")
    if data["inputs"] != identity or seal != f.digest(data):
        raise ValueError("Cached peaks or inputs have changed")
    return inv,blocks,data["events"],seal


def run():
    model = locked()
    inv,_,identity = inputs()
    events = {}
    for key,row in inv.items():
        events[key] = []
        for alt in range(int(row["channels"])):
            y = load_audio(row,int(row["selected_channel"])^alt)
            if abs(len(y)/SR-float(row["seconds"])) > .0001:
                raise ValueError("Unexpected release duration")
            event = peaks(y, model)
            events[key].append(event)
            print(key,alt,len(event["energy"]),len(event["combined"]),flush=True)
            del y
    result = dict(inputs=identity,events=events)
    result["seal"] = f.digest(result)
    write_once(CACHE,result)
    return result["seal"]


if __name__=="__main__":
    print(run())
