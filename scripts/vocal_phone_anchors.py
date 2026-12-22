"""Compare existing event detectors with CMU ARCTIC automatic vowel timing.

Run python -B scripts/vocal_phone_anchors.py at the repository root with
private data/references/controls/phone_anchors/provenance.csv. Each row
identifies the paired originals and their SHA256 values. For each of seven
voices use the first ten shared "a" prompts in the "lab" and "wav" folders:
https://github.com/abearman/cs224s-accent-conversion/tree/1ba0edf58b8b0df94429d8b85bcf355ed8febd10/data/cmu_arctic
Retain each voice's COPYING and README and the original unmodified files.
CMU ARCTIC, Carnegie Mellon University, John Kominek and Alan W. Black.
https://www.isca-archive.org/ssw_2004/kominek04b_ssw.html

The target is the midpoint of each vowel-phone interval from automatic
labels. Midpoints are proxies, not hand-verified nuclei, word boundaries,
syllable counts or field labels. Pauses are included in detector exposure.
The timing controls use labels only after the detectors have run.
"""
import csv
import hashlib
from itertools import combinations
import json
from pathlib import Path
import wave

import numpy as np

from vocal_absence import max_corr
from vocal_phrase_bench import room_response
from vocal_segment_controls import score
from vocal_segments import (ROOT, OUT, SR, candidates, envelopes, spectral_centers, time_s)

BASE = ROOT/"controls"/"phone_anchors"
DEST = OUT/"phone_anchors"/"report.json"
SPEAKERS = ("awb","bdl","clb","jmk","ksp","rms","slt")
PROMPTS = tuple(f"arctic_a{i:04d}" for i in range(1,11))
VOWELS = frozenset("aa ae ah ao aw ax ay eh er ey ih iy ow oy uh uw".split())
CONSONANTS = frozenset("b ch d dh f g hh jh k l m n ng p r s sh t th v w y z zh".split())
PAUSES = frozenset(("pau","ssil"))
METHODS = ("energy","spectral60","spectral40","loose")
CONDITIONS = ("original","white12","room_pink6")
RANDOMIZATIONS = 199
SEED = 840210
TOLERANCE = .05


def labels(text, duration):
    """Native lab rows give successive phone end times in seconds."""
    rows = text.splitlines()
    if not rows or rows[0].strip() != "#":
        raise ValueError("Expected native label header")
    left = 0.
    centers, sequence = [], []
    first, last = None, None
    for row in rows[1:]:
        value, _, phone = row.split()
        right = float(value)
        if not left < right <= duration or phone not in VOWELS|CONSONANTS|PAUSES:
            raise ValueError("Unexpected label type or non-monotone time")
        if phone not in PAUSES:
            if first is None:
                first = left
            last = right
            sequence.append(phone)
            if phone in VOWELS:
                centers.append((left+right)/2)
        left = right
    if not centers or duration-left >= .020:
        raise ValueError("Empty or inconsistent alignment")
    return dict(centers=np.array(centers), first=first, last=last,
                count=len(sequence), tail_s=duration-left,
                sequence_sha256=hashlib.sha256(" ".join(sequence).encode()).hexdigest())


def inventory(root=BASE):
    with (root/"provenance.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    cells = {}
    digests = set()
    for item in rows:
        key = item["speaker"], item["utterance"]
        if key in cells:
            raise ValueError("Duplicate speaker/prompt")
        for col, checksum in (("relative_path","sha256"),("label_path","label_sha256")):
            path = (root/item[col]).resolve()
            path.relative_to(root.resolve())
            if hashlib.sha256(path.read_bytes()).hexdigest() != item[checksum]:
                raise ValueError("Incorrect media or alignment checksum")
        with wave.open(str(root/item["relative_path"])) as f:
            if (f.getframerate(),f.getnchannels(),f.getsampwidth()) != (SR,1,2):
                raise ValueError("Expected mono PCM16 at 16 kHz")
            raw = f.readframes(f.getnframes())
        digest = hashlib.sha256(raw).hexdigest()
        if digest in digests or digest != item["pcm_sha256"]:
            raise ValueError("Duplicate or altered PCM")
        digests.add(digest)
        x = np.frombuffer(raw,dtype="<i2").astype(float)/32768.
        times = labels((root/item["label_path"]).read_text(encoding="ascii"),len(x)/SR)
        if times["sequence_sha256"] != item["phone_sequence_sha256"]:
            raise ValueError("Phone sequence metadata changed")
        cells[key] = dict(x=x, text_digest=item["prompt_sha256"], **times)
    if set(cells) != {(s,p) for s in SPEAKERS for p in PROMPTS}:
        raise ValueError("Need all seven voices for each shared prompt")
    for prompt in PROMPTS:
        for name in ("text_digest","sequence_sha256"):
            if len({cells[s,prompt][name] for s in SPEAKERS}) != 1:
                raise ValueError("Mismatched shared prompt or non-pause phone sequence")
    return cells


def detect(x):
    """Match vocal_segments.synthetic without label-dependent trimming."""
    bands, power = envelopes(x)
    return dict(energy=[time_s(i) for i,_ in candidates(bands["mid"],4)],
                spectral60=spectral_centers(power), spectral40=spectral_centers(power,.40),
                loose=[time_s(i) for i,_ in candidates(bands["mid"],2)])


def target_level(x):
    rms = np.sqrt(np.mean(x*x))
    if rms <= 0 or not np.isfinite(rms):
        raise ValueError("Expected finite, nonzero signal")
    return rms


def scenario(x, condition, seed):
    """Independent synthetic perturbations per utterance. No change to label times."""
    if condition == "original":
        return x
    white = np.random.default_rng(seed).standard_normal(len(x))
    if condition == "white12":
        return x+white*(target_level(x)/target_level(white))*10**(-12/20)
    if condition != "room_pink6":
        raise ValueError("Unknown condition")
    h = room_response(seed+10000)
    n = 1 << (len(x)+len(h)-2).bit_length()
    y = np.fft.irfft(np.fft.rfft(x,n)*np.fft.rfft(h,n),n)[:len(x)]
    f = np.fft.rfftfreq(len(x),1/SR)
    noise = np.fft.irfft(np.fft.rfft(white)/np.sqrt(np.maximum(f,70.)),n=len(x))
    y *= target_level(x)/target_level(y)
    return y+noise*target_level(y)/target_level(noise)*10**(-6/20)


def matches(a,b,tol=TOLERANCE):
    """Maximum matching size for sorted centers at a fixed tolerance.

    Greedy earliest feasible pairing is used for the null counts only.
    The existing dynamic program also minimizes error and supplies all
    observed timestamps. Tests check equality of the two match counts.
    """
    i = j = n = 0
    while i < len(a) and j < len(b):
        if a[i]+tol+1.e-12 < b[j]:
            i += 1
        elif b[j]+tol+1.e-12 < a[i]:
            j += 1
        else:
            i += 1
            j += 1
            n += 1
    return n


def timing_controls(cell, others, seed):
    """Circular shifts preserve count and cyclic spacing within non-pause bounds."""
    x = cell["centers"]
    first = cell["first"]
    span = cell["last"]-first
    if span <= .2:
        raise ValueError("Too short for a 100 ms circular shift")
    offsets = np.random.default_rng(seed).uniform(.100,span-.100,size=(RANDOMIZATIONS,1))
    shifted = np.sort(first+np.mod(x[None]-first+offsets,span),axis=1)
    donor = [first+span*(y["centers"]-y["first"])/(y["last"]-y["first"]) for y in others]
    if any(len(z)!=len(x) for z in donor):
        raise ValueError("Mismatched spoken prompt")
    uniform = first+span*(np.arange(len(x))+.5)/len(x)
    return shifted.tolist(),[z.tolist() for z in donor],uniform


def totals(rows):
    tp = sum(r["tp"] for r in rows)
    fp = sum(r["fp"] for r in rows)
    fn = sum(r["fn"] for r in rows)
    errors = [b-a for r in rows for a,b in r["matches"]]
    return dict(tp=tp, fp=fp, fn=fn, precision=tp/(tp+fp) if tp+fp else None,
                recall=tp/(tp+fn), f1=2*tp/(2*tp+fp+fn),
                median_abs_ms=float(np.median(np.abs(errors))*1000) if errors else None,
                median_signed_ms=float(np.median(errors)*1000) if errors else None)


def evaluate(cells, observations, controls):
    measures = {}
    for milliseconds in (30,50,80):
        rows = {k:score(cells[k]["centers"],y,milliseconds/1000) for k,y in observations.items()}
        measures[str(milliseconds)] = totals(rows.values())
        if milliseconds == 50:
            primary = rows
    base = measures["50"]
    denominator = 2*base["tp"]+base["fp"]+base["fn"]
    random = np.zeros(RANDOMIZATIONS,dtype=int)
    donor = 0.
    for k,y in observations.items():
        shifts,others,_ = controls[k]
        random += [matches(t,y) for t in shifts]
        donor += np.mean([matches(t,y) for t in others])
    null = 2*random/denominator
    return dict(tolerances_ms=measures, shifted_f1_median=float(np.median(null)),
                shifted_f1_95th=float(np.quantile(null,.95)), donor_f1=float(2*donor/denominator),
                by_voice={s:totals([v for k,v in primary.items() if k[0]==s]) for s in SPEAKERS},
                by_prompt={p:totals([v for k,v in primary.items() if k[1]==p]) for p in PROMPTS})


def run():
    cells = inventory()
    keys = sorted(cells)
    maximum = 0.
    copies = []
    for i,j in combinations(keys,2):
        x,y = sorted((cells[i]["x"],cells[j]["x"]),key=len)
        r = max_corr(x,y)
        maximum = max(maximum,r)
        if r > .95:
            copies.append([i,j,r])
    control = {k:timing_controls(cells[k],[cells[s,k[1]] for s in SPEAKERS if s!=k[0]],
                                  SEED+50000+i) for i,k in enumerate(keys)}
    oracle = totals([score(cells[k]["centers"],control[k][2]) for k in keys])
    result = dict(clips=len(cells), voices=len(SPEAKERS), prompts=len(PROMPTS), seed=SEED,
                  seconds=sum(len(c["x"]) for c in cells.values())/SR,
                  vowels=sum(len(c["centers"]) for c in cells.values()),
                  phones=sum(c["count"] for c in cells.values()), max_corr=maximum,
                  copy_flags=copies, uniform_oracle=oracle, randomizations=RANDOMIZATIONS,
                  provenance_sha256=hashlib.sha256((BASE/"provenance.csv").read_bytes()).hexdigest(),
                  conditions={}, detections={},
                  limits="CMU ARCTIC automatic alignments can be wrong. A vowel interval midpoint "
                  "need not be the acoustic nucleus. Seven voices read ten shared prompts. Noise "
                  "runs reuse the same clips. Donor controls use known active spans. Circular nulls "
                  "are descriptive. No inference of words, language or species.")
    for cond in CONDITIONS:
        found = {k: detect(scenario(cells[k]["x"],cond,SEED+i)) for i,k in enumerate(keys)}
        result["detections"][cond] = {"/".join(k):times for k,times in found.items()}
        result["conditions"][cond] = {m:evaluate(cells,{k:f[m] for k,f in found.items()},control)
                                      for m in METHODS}
    DEST.parent.mkdir(parents=True,exist_ok=True)
    DEST.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf8")
    return result


if __name__ == "__main__":
    report = run()
    print("Clips", report["clips"], "vowel targets",report["vowels"],
          "oracle F1",report["uniform_oracle"]["f1"],"max r",report["max_corr"])
    for condition,panel in report["conditions"].items():
        for method,item in panel.items():
            s = item["tolerances_ms"]["50"]
            print(condition,method,"P/R/F1",*[round(s[k],4) for k in ("precision","recall","f1")],
                  "shift median",round(item["shifted_f1_median"],4),"donor",round(item["donor_f1"],4))
