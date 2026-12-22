"""Read-speech control using the same L2-ARCTIC WAV with two phone tiers.

Run python -B scripts/vocal_reviewed_anchors.py after vocal_phone_anchors.py.
Private, noncommercial research only. Retain the original LICENSE, README.md
and PROMPTS with unmodified audio and annotations in controls/phone_anchors/l2.
Zhao et al., L2-ARCTIC: A Non-native English Speech Corpus, Interspeech 2018.
https://doi.org/10.21437/Interspeech.2018-1110
https://psi.engr.tamu.edu/l2-arctic-corpus-docs/
https://creativecommons.org/licenses/by-nc/4.0/
https://github.com/tienanhdev1401/l2arctic_data/tree/81b4ebae862d238ca58e0367d308b9787511e369

The annotation/ tier is a human review of the original textgrid/ forced
alignment. It does not supply independent hand-marked nucleus times.
Automatic and reviewed timings are never combined into one reference.
Use channel zero, decoded at 16 kHz by the project's standard ffmpeg path.
"""
from collections import Counter
import csv
import hashlib
from itertools import combinations, product
import json
import re

import numpy as np

import vocal_phone_anchors as a
from vocal_scan import decode


BASE = a.BASE/"l2"
DEST = a.DEST.with_name("reviewed.json")
SPEAKERS = ("ABA","SKA","BWC","LXC","ASI","SVBI","HJK","HKK","EBVS","MBMPS","HQTV","PNV")
PROMPTS = tuple(f"arctic_a{i:04d}" for i in (3,5,6,7,8,10))
SETTINGS = (("reviewed","label_path","label_sha256"),("automatic","forced_path","forced_sha256"))
SEED = 518607
PAUSES = frozenset(("","sil","sp","spn"))
INTERVAL = re.compile(r'intervals\s*\[\d+\]:\s*xmin\s*=\s*([0-9.e+-]+)\s*'
                      r'xmax\s*=\s*([0-9.e+-]+)\s*text\s*=\s*"([^"]*)"')


def phone(label):
    """Perceived phone for an edit. Drop stress digits and deviation mark."""
    parts = [s.strip().lower() for s in label.split(",")]
    if len(parts) == 1:
        value, edit = parts[0], None
    elif len(parts) == 3 and parts[2] in ("s","d","a"):
        _,value,edit = parts
        if edit == "d" and value != "sil":
            raise ValueError("Unexpected deletion label")
    else:
        raise ValueError("Unknown edit format")
    value = value.rstrip("0123456789*")
    if value not in a.VOWELS|a.CONSONANTS|PAUSES|{"err"}:
        raise ValueError("Unknown phone symbol")
    return value,edit


def tier(text, duration):
    matches = re.findall(r'name\s*=\s*"phones"(.*?)(?:item \[\d+\]:|$)',text,re.S)
    if len(matches) != 1:
        raise ValueError("Need one phone tier")
    block = matches[0]
    rows = INTERVAL.findall(block)
    expected = re.search(r"intervals:\s*size\s*=\s*(\d+)",block)
    if not expected or len(rows) != int(expected[1]):
        raise ValueError("Incomplete phone intervals")
    first = last = None
    previous = 0.
    edits = Counter()
    centers = []
    for start,end,label in rows:
        start,end = float(start),float(end)
        if not start < end or abs(start-previous) > 1e-7:
            raise ValueError("Invalid phone boundaries")
        previous = end
        value,edit = phone(label)
        if edit:
            edits[edit] += 1
        if value == "err":
            edits["uncertain"] += 1
        if value in PAUSES:
            continue
        if first is None:
            first = start
        last = end
        if value in a.VOWELS:
            centers.append((start+end)/2)
    if not centers or abs(previous-duration) > 2/44100:
        raise ValueError("Missing vowel proxy or mismatched WAV duration")
    return dict(centers=np.array(centers), first=first, last=last, edits=edits)


def inventory(original, root=BASE):
    cells = {}
    digests = set()
    with (root/"provenance.csv").open(encoding="utf-8-sig",newline="") as stream:
        for r in csv.DictReader(stream):
            key = r["speaker"],r["utterance"]
            if key in cells or r["license"] != "CC BY-NC 4.0":
                raise ValueError("Duplicate or unexpected provenance")
            if r["prompt_sha256"] != original[a.SPEAKERS[0],key[1]]["text_digest"]:
                raise ValueError("Shared prompt hash changed")

            def verified(path, checksum):
                f = (root/r[path]).resolve()
                f.relative_to(root.resolve())
                if hashlib.sha256(f.read_bytes()).hexdigest() != r[checksum]:
                    raise ValueError("Source fingerprint changed")
                return f

            y = decode(verified("relative_path","sha256")).astype(float)
            digest = hashlib.sha256(y).digest()
            duration = float(r["duration_s"])
            if digest in digests or abs(len(y)/a.SR-duration) > 2/a.SR:
                raise ValueError("Duplicate or unexpected recording")
            digests.add(digest)
            pair = {name: tier(verified(path,checksum).read_text(encoding="utf-8-sig"),duration)
                    for name,path,checksum in SETTINGS}
            if pair["automatic"]["edits"].get("s",0):
                raise ValueError("Unexpected manual substitution in the automatic tier")
            cells[key] = dict(x=y, **pair)
    if set(cells) != set(product(SPEAKERS,PROMPTS)):
        raise ValueError("Missing speaker or shared prompt")
    return cells


def reuse(cells, original):
    """Maximum unchanged-speed absolute correlation over each shorter waveform."""
    result = {}
    for name,pairs in (("within",combinations(cells.items(),2)),
                       ("against_cmu",product(cells.items(),original.items()))):
        maximum = 0.
        flags = []
        n = 0
        for (k,left),(j,right) in pairs:
            x,y = sorted((left["x"],right["x"]),key=len)
            r = a.max_corr(x,y)
            maximum = max(maximum,r)
            if r > .95:
                flags.append([k,j,r])
            n += 1
        result[name] = dict(comparisons=n,maximum=maximum,flags=flags)
    return result


def controls(labels):
    out = {}
    for i,(speaker,prompt) in enumerate(sorted(labels)):
        ref = labels[speaker,prompt]
        shifts,_,uniform = a.timing_controls(ref,[],SEED+i+10000)
        donors = []
        for donor in SPEAKERS:
            if donor == speaker:
                continue
            other = labels[donor,prompt]
            # Edits can change the number of vowels. Preserve each donor's
            # actual count, and account for it in the pooled denominator.
            progress = (other["centers"]-other["first"])/(other["last"]-other["first"])
            donors.append((ref["first"]+progress*(ref["last"]-ref["first"])).tolist())
        out[speaker,prompt] = shifts,donors,uniform
    return out


def evaluate(labels, found, timing):
    metrics = {}
    for ms in (30,50,80):
        rows = {k:a.score(labels[k]["centers"],times,ms/1000) for k,times in found.items()}
        metrics[str(ms)] = a.totals(rows.values())
        if ms == 50:
            primary = rows
    base = metrics["50"]
    null = np.zeros(a.RANDOMIZATIONS,dtype=int)
    donor_hits = donor_total = 0
    for k,times in found.items():
        shifted,donors,_ = timing[k]
        null += [a.matches(ref,times) for ref in shifted]
        for ref in donors:
            donor_hits += a.matches(ref,times)
            donor_total += len(ref)+len(times)
    shuffled = 2*null/(2*base["tp"]+base["fp"]+base["fn"])
    return dict(tolerances_ms=metrics, shifted_f1_median=float(np.median(shuffled)),
                shifted_f1_95th=float(np.quantile(shuffled,.95)),
                donor_f1=2*donor_hits/donor_total,
                by_voice={s:a.totals([v for k,v in primary.items() if k[0]==s]) for s in SPEAKERS},
                by_prompt={p:a.totals([v for k,v in primary.items() if k[1]==p]) for p in PROMPTS})


def run():
    original = a.inventory()
    cells = inventory(original)
    result = dict(seed=SEED, clips=len(cells), voices=len(SPEAKERS), prompts=len(PROMPTS),
                  seconds=sum(len(c["x"]) for c in cells.values())/a.SR,
                  provenance_sha256=hashlib.sha256((BASE/"provenance.csv").read_bytes()).hexdigest(),
                  edits=dict(sum((c["reviewed"]["edits"] for c in cells.values()),Counter())),
                  label_agreement={}, comparisons={}, reuse=reuse(cells,original),
                  limits="Same audio and related alignments in both comparisons. The reviewer "
                         "could retain forced labels. No direct nucleus marking. Repeated "
                         "speakers, prompts and acoustic variants. No dialect inference.")
    for ms in (0,10,30,50,80):
        result["label_agreement"][str(ms)] = a.totals([
            a.score(c["reviewed"]["centers"],c["automatic"]["centers"],ms/1000)
            for c in cells.values()])
    observations = {cond: {k:a.detect(a.scenario(cells[k]["x"],cond,SEED+i))
                           for i,k in enumerate(sorted(cells))} for cond in a.CONDITIONS}
    for name,_,_ in SETTINGS:
        labels = {k:c[name] for k,c in cells.items()}
        timing = controls(labels)
        response = dict(vowels=sum(len(x["centers"]) for x in labels.values()),
                        oracle_uniform=a.totals([a.score(labels[k]["centers"],timing[k][2])
                                                 for k in labels]),conditions={})
        for cond, found in observations.items():
            response["conditions"][cond] = {
                m:evaluate(labels,{k:v[m] for k,v in found.items()},timing) for m in a.METHODS}
        result["comparisons"][name] = response
    DEST.parent.mkdir(parents=True,exist_ok=True)
    DEST.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf8")
    return result


if __name__ == "__main__":
    report = run()
    print("Reviewed edits",report["edits"],"reuse",report["reuse"])
    for name,panel in report["comparisons"].items():
        print(name,panel["vowels"])
        for cond,methods in panel["conditions"].items():
            print(cond,{k:round(v["tolerances_ms"]["50"]["f1"],4) for k,v in methods.items()})
