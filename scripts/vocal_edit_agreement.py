"""Are continuous pitch and LPC estimates reproducible across known edits?

Run from repo root after vocal_scan, vocal_overlap and native_check:
python -B scripts/vocal_edit_agreement.py --local
Uses inventory-selected channels, edit maps and unlabelled audio only.
No listening keys, annotations or review files. All measurements are private.

Deduplicate each target clock at each 20 ms step. Prefer strong native
intervals, then fixed and speed-adjusted overlap maps. Compare features with
the same reference displaced by 0.5 s in a continuous edit. Overlapping
frames and reused source recordings are dependent. Neither version is a
physical ground truth for pitch, resonances, speaker identity or anatomy.
"""
import argparse
import csv
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

if __name__ == "__main__":
    for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[name] = "1"

import numpy as np

import vocal_formant_audit as fa
from vocal_scan import ROOT, OUT

RATE = fa.RATE
HOP = 20  # ms
FLOOR = -65
DEST = OUT/"edit_agreement"
METHODS = ("pitch30", "pitch80", "consensus", "lpc30", "lpc80", "first_two",
           "stable", "low_pitch", "both")


@dataclass(frozen=True)
class Edit:
    query: str
    reference: str
    first: float
    last: float
    rate: float
    offset: float
    kind: str

    def reference_s(self, query_s):
        return query_s*self.rate+self.offset


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def overlap(row, lookup):
    a, b = (lookup[Path(row["file_"+k])] for k in "ab")
    if {a["role"], b["role"]} != {"target", "mixed"}:
        return None
    rate = float(row["seconds_b_per_second_a"])
    if not .95 < rate < 1.05 or row["method"] not in ("speed_fit", "fixed"):
        raise ValueError("Unknown edit")
    start, end = [{k: float(row[k+"_"+field+"_s"]) for k in "ab"} for field in ("start", "end")]
    if abs((end["a"]-start["a"])*rate-(end["b"]-start["b"])) > .001:
        raise ValueError("Edit durations disagree")
    if a["role"] == "target":
        key = "a"
    else:
        a, b, rate, key = b, a, 1/rate, "b"
    other = "b" if key == "a" else "a"
    return Edit(a["id"], b["id"], start[key], end[key], rate,
                start[other]-rate*start[key], row["method"])


def load_maps(inventory):
    lookup = {ROOT/r["path"]: r for r in inventory.values()}
    files = [OUT/"inventory.csv", OUT/"overlap.csv"]
    edits = [v for row in rows(files[1]) if (v := overlap(row, lookup)) is not None]
    for folder in (OUT/"native_check", OUT/"native_check/dense"):
        for file in sorted(folder.glob("*.json")):
            r = json.loads(file.read_text(encoding="utf8"))
            q, ref = r["query"], r["reference"]
            if inventory[q]["role"] != "target" or inventory[ref]["role"] != "mixed":
                continue
            if any(inventory[k]["sha256"] != r["source_hashes"][k] for k in (q, ref)):
                raise ValueError("Stale native map")
            files.append(file)
            for group in r["offsets"]:
                offset = group["lag_samples"]/r["sr"]
                for span in group["intervals"]:
                    a, b = span["query_start_s"], span["query_end_s"]
                    if abs((a+offset)*r["sr"]-span["reference_start_sample"]) > 1:
                        raise ValueError("Invalid native alignment")
                    edits.append(Edit(q, ref, a, b, 1., offset, "native"))
    if not any(e.kind == "native" for e in edits):
        raise ValueError("No native edit matches")
    return edits, {str(p): digest(p) for p in files}


def select(edits):
    """One deterministic map per target-clock point, irrespective of scores."""
    ranks = {"native": 0, "fixed": 1, "speed_fit": 2}
    chosen = {}
    for e in sorted(edits, key=lambda r: (ranks[r.kind], r.first, -r.last, r.reference, r.offset)):
        # Keep the full physical 80 ms frame within the interval in each clock.
        margin = .04*max(1., 1/e.rate)
        first = int(np.ceil((1000*(e.first+margin)-10)/HOP-1.e-8))
        last = int(np.floor((1000*(e.last-margin)-10)/HOP+1.e-8))
        for i in range(first, last+1):
            chosen.setdefault((e.query, i), e)
    return sorted(chosen.items())


def decode(row):
    path = ROOT/row["path"]
    path.resolve().relative_to(ROOT.resolve())
    if digest(path) != row["sha256"]:
        raise ValueError("Stale inventory")
    channel = int(row["selected_channel"])
    if not 0 <= channel < int(row["channels"]):
        raise ValueError("Invalid channel")
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-nostdin", "-xerror",
                                   "-threads", "1", "-i", str(path), "-map", "0:a:0",
                                   "-af", f"pan=mono|c0=c{channel}", "-ar", str(RATE),
                                   "-f", "f32le", "pipe:1"])
    return np.frombuffer(raw, dtype="<f4")


def frame(y, center):
    i, n = round(center*RATE), round(.04*RATE)
    if i < n or i+n > len(y):
        raise ValueError("Window outside recording")
    x = y[i-n:i+n].astype(float)
    if not np.isfinite(x).all():
        raise ValueError("Nonfinite samples")
    return x


def features(y):
    if np.std(y) < 10**(FLOOR/20):
        return None
    short = y[round(.025*RATE):-round(.025*RATE)]
    f0, other = fa.pitch(y), fa.pitch(short)
    long = dict(fa.methods(fa.lpc(y), f0))
    first = long["lpc10"]
    out = dict(pitch30=other, pitch80=f0, consensus=None, lpc80=first,
               lpc30=fa.lpc(short, (10,))[10], first_two=None if first is None else first[:2],
               **{k: long[k] for k in ("stable", "low_pitch", "both")})
    return {k: v.tolist() if isinstance(v, np.ndarray) else v for k, v in out.items()}


def cents(a, b):
    return float(1200*np.log2(a/b))


def consensus(a, b, c):
    """30/80 ms agreement plus a 90-cent step limit on both sides."""
    center = b["pitch80"]
    if center is None or b["pitch30"] is None or abs(cents(center, b["pitch30"])) > 50:
        return None
    if any(p["pitch80"] is None or abs(cents(center, p["pitch80"])) > 90 for p in (a, c)):
        return None
    return center


def measure(edits, inventory):
    pairs = select(edits)
    files = sorted({k for _, e in pairs for k in (e.query, e.reference)})
    audio = {k: decode(inventory[k]) for k in files}
    active = []
    run = 0
    for (q, i), e in pairs:
        t = (i*HOP+10)/1000
        u = e.reference_s(t)
        x, y = frame(audio[q], t), frame(audio[e.reference], u)
        a, b = features(x), features(y)
        if a is None or b is None:
            continue
        # Waveform similarity is measured separately. Never maximize it to
        # choose a version, adjust the map, or filter the observed results.
        axis = np.arange(len(x))-len(x)//2
        aligned = np.interp(axis*e.rate, axis, y)
        corr = float(np.corrcoef(x, aligned)[0, 1]) if np.std(aligned) else 0.
        if (not active or active[-1]["query"] != q or active[-1]["i"]+1 != i
                or active[-1]["ref"] != e.reference or active[-1]["kind"] != e.kind
                or abs(active[-1]["u"]+e.rate*HOP/1000-u) > .002):
            run += 1
        active.append(dict(query=q, ref=e.reference, i=i, t=t, u=u, run=run, kind=e.kind,
                           rate=e.rate, same_channel=inventory[q]["selected_channel"] ==
                           inventory[e.reference]["selected_channel"], wave_r=corr, a=a, b=b))
    for a, b, c in zip(active, active[1:], active[2:]):
        if a["run"] == c["run"]:
            for k in ("a", "b"):
                b[k]["consensus"] = consensus(a[k], b[k], c[k])
    return active, len(pairs)


def distance(a, b, rate):
    """Reference clock runs at du/dt=rate, so scale its frequencies by rate."""
    if np.isscalar(a):
        d = abs(cents(a, b*rate))
        return d <= 50, d
    x, y = np.asarray(a), np.asarray(b)*rate
    return bool((abs(x-y) <= fa.tolerance(x)).all()), float(abs(x-y).max())


def agreement(rows, key):
    matched = []
    triplets = []
    query = reference = 0
    for j, r in enumerate(rows):
        a, b = r["a"][key], r["b"][key]
        query += a is not None
        reference += b is not None
        if a is None or b is None:
            continue
        correct, err = distance(a, b, r["rate"])
        matched.append((correct, err))
        if j+25 < len(rows) and rows[j+25]["run"] == r["run"] and rows[j+25]["i"] == r["i"]+25:
            shifted = rows[j+25]
            c = shifted["b"][key]
            if c is not None:
                triplets.append((correct, distance(a, c, shifted["rate"])[0]))
    return dict(query=query, reference=reference, both=len(matched),
                agree=sum(r[0] for r in matched),
                median_error=float(np.median([r[1] for r in matched])) if matched else None,
                triplets=len(triplets), aligned=sum(r[0] for r in triplets),
                displaced=sum(r[1] for r in triplets))


def changes(rows, key):
    """100 ms changes, conditioning on a >=75 cent change in the query."""
    pairs, triples = [], []
    for j, r in enumerate(rows):
        if j+5 >= len(rows) or rows[j+5]["run"] != r["run"] or rows[j+5]["i"] != r["i"]+5:
            continue
        a, b = rows[j], rows[j+5]
        if any(x[k][key] is None for x in (a, b) for k in ("a", "b")):
            continue
        delta = cents(b["a"][key], a["a"][key])
        if abs(delta) < 75:
            continue

        def agree(left, right):
            diff = cents(right["b"][key]*right["rate"], left["b"][key]*left["rate"])
            return abs(diff-delta) <= 50

        good = agree(a, b)
        pairs.append(good)
        if j+30 >= len(rows) or rows[j+30]["run"] != r["run"] or rows[j+30]["i"] != r["i"]+30:
            continue
        left, right = rows[j+25], rows[j+30]
        if left["b"][key] is not None and right["b"][key] is not None:
            triples.append((good, agree(left, right)))
    return dict(both=len(pairs), agree=sum(pairs), triplets=len(triples),
                aligned=sum(r[0] for r in triples), displaced=sum(r[1] for r in triples))


def summary(rows):
    if not rows:
        return {}
    return dict(active=len(rows), runs=len({r["run"] for r in rows}),
                median_abs_wave_r=float(np.median([abs(r["wave_r"]) for r in rows])),
                measures={k: agreement(rows, k) for k in METHODS},
                dynamics={k: changes(rows, k) for k in ("pitch80", "consensus")})


def run():
    start = time.perf_counter()
    inventory = {r["id"]: r for r in rows(OUT/"inventory.csv")}
    edits, hashes = load_maps(inventory)
    values, full = measure(edits, inventory)
    grouped = {}
    for flag in ("query", "kind", "same_channel"):
        for name in sorted({r[flag] for r in values}):
            grouped[f"{flag}/{name}"] = summary([r for r in values if r[flag] == name])
    result = dict(mapped=full, active=len(values), rate=RATE, hop_ms=HOP, floor_db=FLOOR,
                  inputs=hashes, scripts={p.name: digest(p) for p in map(Path, (__file__, fa.__file__))},
                  numpy=np.__version__, total=summary(values), breakdown=grouped, frames=values,
                  elapsed_s=round(time.perf_counter()-start, 3),
                  scope="Dependence across edits, reused query material and overlapping frames. "
                        "Conditional agreement measures reproducibility, never physical accuracy. "
                        "Pitch error in cents; LPC maximum absolute error in Hz. Placebo counts "
                        "are restricted to the same complete triplets. Run dynamics count endpoint "
                        "changes, which may include octave errors.")
    DEST.mkdir(parents=True, exist_ok=True)
    tmp = DEST/"metrics.part"
    tmp.write_text(json.dumps(result, allow_nan=False)+"\n", encoding="utf8")
    tmp.replace(DEST/"metrics.json")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", required=True, action="store_true")
    parser.parse_args()
    report = run()
    print(report["mapped"], report["active"], report["elapsed_s"])
    print(report["total"])
