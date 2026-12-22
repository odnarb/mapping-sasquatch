"""Can short sound sequences transfer between speakers and to new sentences?

Best-case English control using automatic phone boundaries on both sides.
The search knows the phone count but not the identities. It excludes spans
that cross a marked pause. Each candidate bank contains one different speaker.
Data from CMU ARCTIC (Kominek and Black), supplied separately. Retain credits
and original license files. Evaluates speech matching, never generates text.
"""
import argparse
from collections import defaultdict
import csv
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import wave

import numpy as np
from vocal_scan import ROOT, OUT, SR

BASE = ROOT / "controls/phone_anchors"
BINS, PARTS = 24, 12


def verify(base, row, field, sha):
    p = (base/row[field]).resolve()
    p.relative_to(base.resolve())
    if hashlib.sha256(p.read_bytes()).hexdigest() != row[sha]:
        raise ValueError("Reference checksum mismatch")
    return p


def utterance(base, row):
    audio = verify(base, row, "relative_path", "sha256")
    lab = verify(base, row, "label_path", "label_sha256")
    with wave.open(str(audio), "rb") as w:
        if (w.getnchannels(), w.getframerate(), w.getsampwidth()) != (1, SR, 2):
            raise ValueError("Need mono PCM16 at 16 kHz")
        x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(float)/32768
    labels, last = [], 0.
    for line in lab.read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        end, _, tag = line.split()
        end = float(end)
        if not last < end <= len(x)/SR + .03:
            raise ValueError("Invalid phone interval")
        labels.append((last, end, tag))
        last = end
    return x, labels


def features(x):
    """Log filter energies at 5 ms hops and 25 ms windows. No phoneme labels."""
    frame, hop = 400, 80
    win = np.lib.stride_tricks.sliding_window_view(np.pad(x, frame//2), frame)[::hop]
    power = np.abs(np.fft.rfft(win*np.hanning(frame), 512))**2
    f = np.fft.rfftfreq(512, 1/SR)
    edges = np.geomspace(700+80, 700+6200, BINS+2)-700
    lo = (f[None,:]-edges[:-2,None])/(edges[1:-1]-edges[:-2])[:,None]
    hi = (edges[2:,None]-f[None,:])/(edges[2:]-edges[1:-1])[:,None]
    mel = np.log(power @ np.maximum(np.minimum(lo, hi), 0).T+1e-7)
    mel -= mel.mean(axis=1, keepdims=True)
    return mel, np.arange(len(mel)) * hop/SR


def norm(x, dims=-1):
    return x/np.maximum(1.e-10, np.sqrt((x*x).sum(axis=dims, keepdims=True)))


@dataclass
class Clips:
    prompt: np.ndarray
    phone: np.ndarray
    duration: np.ndarray
    static: np.ndarray
    series: np.ndarray


def bank(items, count):
    if count < 1:
        raise ValueError("Positive number of phones required")
    prompts, phones, lengths, values = [], [], [], []
    for prompt, seq, rows, pos in items:
        for j in range(len(seq)-count+1):
            group = seq[j:j+count]
            if any(s[2] in {"pau", "ssil", "sil"} for s in group):
                continue
            start, end = group[0][0], group[-1][1]
            middle = start + (np.arange(PARTS)+.5)*(end-start)/PARTS
            indices = np.clip(np.rint(middle/(pos[1]-pos[0])).astype(int), 0, len(pos)-1)
            values.append(rows[indices])
            prompts.append(prompt)
            phones.append(" ".join(s[2] for s in group))
            lengths.append(end-start)
    if not values:
        raise ValueError("No non-pause spans of requested length")
    x = np.array(values, dtype=np.float32)
    # Global normalization per feature channel within this speaker's reference set.
    # Unsupervised but transductive: requires access to the other utterances.
    x = (x-x.mean(axis=(0,1))) / np.maximum(x.std(axis=(0,1)), .05)
    return Clips(np.array(prompts), np.array(phones), np.array(lengths),
                 norm(x.mean(axis=1)), norm(x))


def warp(cost, radius=2):
    """Batched fixed-endpoint path. Diagonal weight 2, up/left weight 1."""
    n, m = cost.shape[:2]
    if n != m or n < 1 or radius < 0:
        raise ValueError("Expected square distance grids")
    prev = [None]*n
    for i in range(n):
        row = [None]*n
        for j in range(max(0, i-radius), min(n, i+radius+1)):
            c = cost[i, j]
            if i == j == 0:
                row[0] = 2*c
                continue
            items = []
            if i and j:
                items.append(prev[j-1]+2*c)
            if i and prev[j] is not None:
                items.append(prev[j]+c)
            if j and row[j-1] is not None:
                items.append(row[j-1]+c)
            best = items[0]
            for v in items[1:]:
                best = np.minimum(best, v)
            row[j] = best
        prev = row
    return prev[-1]/(2*n)


def distances(a, b, full=True, batch=64):
    yield "duration", np.abs(np.log(a.duration[:,None]/b.duration[None,:]))
    yield "static", 1-a.static @ b.static.T
    na, nb = len(a.phone), len(b.phone)
    x, y = a.series.reshape(na, -1), b.series.reshape(nb, -1)
    yield "aligned", 1-(x @ y.T)/PARTS
    yield "reversed", 1-(x @ b.series[:,::-1].reshape(nb, -1).T)/PARTS
    if full:
        result = np.empty((na,nb), np.float32)
        for i in range(0, na, batch):
            q = a.series[i:i+batch]
            grid = 1-q.reshape(-1,BINS) @ b.series.reshape(-1,BINS).T
            grid = grid.reshape(len(q), PARTS, nb, PARTS).transpose(1,3,0,2)
            result[i:i+batch] = warp(grid)
        yield "dtw", result


def scores(a, b, distance, novel):
    allowed = (a.prompt[:,None] != b.prompt[None,:]) if novel else np.ones_like(distance, bool)
    if not np.all(allowed.any(axis=1)):
        raise ValueError("No candidates")
    truth = allowed & (a.phone[:,None] == b.phone[None,:])
    masked = np.where(allowed, distance, np.inf)
    best = masked.min(axis=1)
    # Fractional credit for tied best candidates. Target identity, not recording time.
    tied = masked == best[:,None]
    credit = (truth & tied).sum(axis=1)/tied.sum(axis=1)
    chance = truth.sum(axis=1)/allowed.sum(axis=1)
    return np.column_stack((best, truth.any(axis=1), credit, chance, allowed.sum(axis=1)))


def summarize(records, rate=.05):
    out = []
    for (method, novel), by_pair in sorted(records.items()):
        dev = np.concatenate([v for (a, b), v in by_pair.items() if a < 2 and b < 2])
        test_pairs = {p:v for p,v in by_pair.items() if min(p) >= 2}
        test = np.concatenate(list(test_pairs.values()))
        absent = np.sort(dev[dev[:,1] == 0,0])
        # Strictly below an observed development order statistic handles ties.
        limit = absent[int(len(absent)*rate)] if novel and len(absent) else None
        yes = test[:,1].astype(bool)
        right = test[:,2]
        accept = test[:,0] < limit if limit is not None else np.zeros(len(test), bool)
        def part(key):
            group = np.concatenate([v for p,v in test_pairs.items() if p[0] == key])
            ok = group[:,1] > 0
            return round(float(group[ok,2].mean()), 5) if ok.any() else None
        out.append(dict(method=method, different_prompt=novel,
                        n_present=int(yes.sum()), n_absent=int((~yes).sum()),
                        correct_top=float(right.sum()), expected_chance=float(test[:,3].sum()),
                        mean_bank_size=float(test[:,4].mean()),
                        by_query_speaker=[part(k) for k in sorted({p[0] for p in test_pairs})],
                        n_dev_absent=len(absent), cutoff=float(limit) if limit is not None else None,
                        accepted_correct=float(right[accept].sum()) if limit is not None else None,
                        accepted_wrong_present=float((1-right[accept & yes]).sum()) if limit is not None else None,
                        accepted_absent=int((accept & ~yes).sum()) if limit is not None else None))
    return out


def run(base, sizes, full=True):
    items = defaultdict(list)
    source = base / "provenance.csv"
    with source.open("r", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if len({(r["speaker"],r["utterance"]) for r in rows}) != len(rows):
        raise ValueError("Duplicate utterances")
    if len({r["pcm_sha256"] for r in rows}) != len(rows):
        raise ValueError("Duplicate waveforms")
    for row in rows:
        x, labels = utterance(base, row)
        items[row["speaker"]].append((row["utterance"], labels, *features(x)))
    names = sorted(items)
    if len(names) < 4:
        raise ValueError("Need at least four speakers")
    result = dict(source=hashlib.sha256(source.read_bytes()).hexdigest(),
                  design="First two alphabetical speakers calibrate. All ordered pairs of remaining speakers test. One other speaker in bank. Inputs have matched phone-count windows and automatic boundaries. Correlated overlapping probes.",
                  development_speakers=2, test_speakers=len(names)-2, sizes={})
    for n in sizes:
        banks = [bank(items[v], n) for v in names]
        rec = defaultdict(dict)
        for a in range(len(names)):
            for b in range(a+1, len(names)):
                if (a < 2) != (b < 2):
                    continue
                for method, mat in distances(banks[a], banks[b], full):
                    for novel in (False, True):
                        rec[method,novel][a,b] = scores(banks[a], banks[b], mat, novel)
                        rec[method,novel][b,a] = scores(banks[b], banks[a], mat.T, novel)
        summary = summarize(rec)
        result["sizes"][str(n)] = summary
        print(n, [(s["method"], s["different_prompt"], s["n_present"], round(s["correct_top"],1),
                   s["accepted_correct"], s["accepted_absent"]) for s in summary], flush=True)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base", type=Path, default=BASE)
    p.add_argument("--sizes", type=int, nargs="+", default=[1,2,3,4,6,8])
    p.add_argument("--no-dtw", action="store_true")
    p.add_argument("--output", type=Path, default=OUT / "phone_transfer.json")
    args = p.parse_args()
    data = run(args.base, args.sizes, not args.no_dtw)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(data, indent=2, allow_nan=False)+"\n", encoding="utf-8")
