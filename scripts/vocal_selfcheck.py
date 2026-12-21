"""Screen a private inventory for same-track replays at a fixed delay.

Run python scripts/vocal_selfcheck.py after vocal_scan.py. Two disjoint
passages must match for at least two seconds. A match could be a production
element, a replay or other shared audio. It cannot identify the source.
Variable-speed, short, heavily mixed and spectrally stationary repeats may
be missed. No audio, review labels or earlier results are changed.
"""
import argparse
import csv
from collections import defaultdict
from itertools import combinations
from pathlib import Path

import numpy as np

import vocal_overlap as overlap

RATE, HOP, BLOCK = overlap.RATE, overlap.HOP, overlap.BLOCK
STEP = RATE // 10
MIN_SPAN = 2 * RATE


def candidates(x):
    """Find rare matching fingerprints clustered at the same positive delay."""
    index = defaultdict(list)
    for key, t in overlap.fingerprints(x):
        if len(index[key]) <= 8:
            index[key].append(t)
    votes = defaultdict(list)
    for positions in index.values():
        if len(positions) <= 8:
            for i, j in combinations(positions, 2):
                if (j-i)*HOP >= MIN_SPAN - HOP:
                    votes[j-i].append(i)
    for lag, times in votes.items():
        hits = []
        for i in sorted(times):
            if hits and (i - hits[-1])*HOP > RATE:
                if len(hits) >= 4 and (hits[-1]-hits[0])*HOP >= RATE//2:
                    yield lag*HOP, hits
                hits = []
            hits.append(i)
        if len(hits) >= 4 and (hits[-1]-hits[0])*HOP >= RATE//2:
            yield lag*HOP, hits


def changes(x):
    """Conservative veto for sustained tones, silence and steady noise beds."""
    frames = x.reshape(-1, STEP).astype(float)
    power = abs(np.fft.rfft((frames - frames.mean(axis=1, keepdims=True)) * np.hanning(STEP)))**2
    # A single stable sinusoid, including modest amplitude modulation, has
    # nearly all its energy in a few adjacent bins on this 10 Hz grid.
    long_term = power.sum(axis=0)
    if np.partition(long_term, -4)[-4:].sum() >= .95 * long_term.sum():
        return False
    band = power[:, 1:].reshape(len(frames), 10, 20).sum(axis=2)
    db = 10 * np.log10(band + 1e-12)
    return np.median(db.std(axis=0)) >= 2 or np.std(10*np.log10(band.sum(axis=1)+1e-12)) >= 3


def matched_spans(x, delay, hits):
    """Verify all overlapping 500 ms blocks at 100 ms increments."""
    if delay < MIN_SPAN:
        return
    start = max(0, hits[0]*HOP - RATE) // STEP * STEP
    stop = min(len(x)-delay, hits[-1]*HOP + 2*RATE)
    if stop - start < MIN_SPAN:
        return
    def blocks(offset):
        z = x[start+offset:stop+offset]
        a = np.lib.stride_tricks.sliding_window_view(z, BLOCK)[::STEP].astype(float)
        a -= a.mean(axis=1, keepdims=True)
        norm = np.linalg.norm(a, axis=1)
        return a / np.maximum(1e-12, norm[:, None]), norm > 1e-5*np.sqrt(BLOCK)

    a, sound_a = blocks(0)
    b, sound_b = blocks(delay)
    r = (a*b).sum(axis=1)
    for sign in (1, -1):
        keep = (sign * r >= overlap.MIN_R) & sound_a & sound_b
        edges = np.flatnonzero(np.diff(np.r_[False, keep, False]))
        for lo, hi in edges.reshape(-1, 2):
            begin = int(start + lo*STEP)
            # Two spans must not overlap even in a run of tiled copies.
            end = int(start + (hi-1)*STEP + BLOCK)
            end = min(end, begin + (delay//STEP)*STEP)
            if end - begin < MIN_SPAN:
                continue
            if not (changes(x[begin:end]) and changes(x[begin+delay:end+delay])):
                continue
            scores = r[lo:lo+1+(end-begin-BLOCK)//STEP]
            yield (begin/RATE, end/RATE, (begin+delay)/RATE, (end+delay)/RATE,
                   round(float(np.median(scores)), 5), round(float(abs(scores).min()), 5))


def matches(x):
    """Suppress overlapping estimates of the same delay found by adjacent votes."""
    found = set()
    for lag, hits in candidates(x):
        delay = overlap.refine(x, x, lag, hits)
        found.update(matched_spans(x, delay, hits))
    selected = []
    for row in sorted(found, key=lambda z: (z[0]-z[1], -abs(z[4]), z[0])):
        if any(abs((row[2]-row[0])-(s[2]-s[0])) < .016
               and min(row[1], s[1]) > max(row[0], s[0]) for s in selected):
            continue
        selected.append(row)
    return sorted(selected)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path("data/references"))
    p.add_argument("--inventory", type=Path, default=Path("data/analysis/vocal/inventory.csv"))
    p.add_argument("--output", type=Path, default=Path("data/analysis/vocal/selfcheck.csv"))
    args = p.parse_args()
    with args.inventory.open(encoding="utf-8-sig") as f:
        tracks = list(csv.DictReader(f))
    if not tracks:
        p.error("No recordings in inventory")
    rows = []
    for track in sorted(tracks, key=lambda r: r["role"] != "target"):
        path = (args.root/track["path"]).resolve()
        if not path.is_relative_to(args.root.resolve()) or path.name.startswith(("10 911 Call", "06 Music")):
            p.error("Unexpected inventory path")
        result = matches(overlap.decode(path))
        print(track["id"], len(result))
        rows.extend((track["id"], *r) for r in result)
    args.output.parent.mkdir(exist_ok=True, parents=True)
    with args.output.open("w", encoding="utf8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["id", "a_start_s", "a_end_s", "b_start_s", "b_end_s", "median_r", "min_abs_r"])
        writer.writerows(rows)
    print(f"{len(rows)} replay candidates in {len(tracks)} tracks. See {args.output}")


if __name__ == "__main__":
    main()
