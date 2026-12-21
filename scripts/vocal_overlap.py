"""Locate reused audio, including excerpts embedded in longer releases.

Run from the project root with python scripts/vocal_overlap.py. Candidate
offsets come from matching spectral fingerprints. Only runs of correlated
waveform blocks qualify. The CSV contains overlapping hypotheses. Console
totals merge them per file. No-match cases do not rule out copies, edits,
mixes or recording the same event from different microphones.
"""
import argparse
from collections import defaultdict
import csv
from itertools import combinations
from pathlib import Path
import subprocess

import numpy as np

RATE = 4000
HOP = 64  # 16 ms
BLOCK = RATE // 2
MIN_BLOCKS = 6
MIN_R = 0.70


def recordings(root):
    sources = sorted(root.glob("BigfootRecordings_Vol*/*")) + sorted(root.glob("sierra_samurai*.mp3"))
    return [p for p in sources if p.suffix.lower() in {".mp3", ".wav", ".flac"}
            and not p.name.startswith(("10 911 Call", "06 Music"))]


def decode(path):
    data = subprocess.check_output([
        "ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", str(path),
        "-map", "0:a:0", "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"
    ])
    return np.frombuffer(data, dtype="<f4")


def fingerprints(x):
    """Hash the direction of change in eight bands at four nearby times."""
    if len(x) < BLOCK * MIN_BLOCKS:
        return
    frames = np.lib.stride_tricks.sliding_window_view(x, 256)[::HOP]
    band = np.empty((len(frames), 8), dtype=np.float32)
    for i in range(0, len(frames), 4096):
        bins = np.fft.rfft(frames[i:i + 4096] * np.hanning(256), axis=1)
        power = abs(bins[:, 3:123]) ** 2
        band[i:i + len(bins)] = power.reshape(-1, 8, 15).sum(axis=2)
    bits = np.packbits(band[6:] > band[:-6], axis=1)[:, 0]
    keys = np.lib.stride_tricks.sliding_window_view(bits, 19)[:, ::6].copy().view("<u4")
    for i, key in enumerate(keys.ravel().tolist()):
        if 6 <= key.bit_count() <= 26:
            yield key, i


def offsets(tracks):
    """Vote for relative offsets. Cap repetitive hashes to bound work."""
    index = defaultdict(list)
    for n, x in enumerate(tracks):
        for key, i in fingerprints(x):
            values = index[key]
            if len(values) <= 8:
                values.append((n, i))
    votes = defaultdict(list)
    for values in index.values():
        if len(values) > 8:
            continue
        for (a, i), (b, j) in combinations(values, 2):
            if a != b:
                votes[a, b, j-i].append(i)
    for (a, b, delta), hits in votes.items():
        if len(hits) >= 4 and (max(hits) - min(hits)) * HOP > RATE // 2:
            yield a, b, delta * HOP, sorted(hits)


def refine(x, y, delta, hits):
    """Find the sample delay near the approximate hash alignment."""
    scores = np.zeros(2 * HOP + 1)
    for k in np.linspace(0, len(hits)-1, min(len(hits), 16), dtype=int):
        i = hits[k] * HOP
        j = i + delta
        a = x[i:i+BLOCK]
        b = y[j-HOP:j+BLOCK+HOP]
        if len(b) == BLOCK + 2*HOP and len(a) == BLOCK:
            norm = np.linalg.norm(a) * np.linalg.norm(b)
            if norm > 1e-10:
                scores += np.abs(np.correlate(b, a)) / norm
    return delta + int(scores.argmax()) - HOP


def runs(x, y, delta):
    """Confirm continuous runs on a half-second grid. Report half-open bounds."""
    i, j = max(0, -delta), max(0, delta)
    length = min(len(x)-i, len(y)-j) // BLOCK * BLOCK
    if length < MIN_BLOCKS * BLOCK:
        return
    a = x[i:i+length].reshape(-1, BLOCK).astype(np.float64)
    b = y[j:j+length].reshape(-1, BLOCK).astype(np.float64)
    a -= a.mean(axis=1, keepdims=True)
    b -= b.mean(axis=1, keepdims=True)
    rms = np.minimum(np.std(a, axis=1), np.std(b, axis=1))
    r = (a*b).sum(axis=1) / np.maximum(np.linalg.norm(a, axis=1)*np.linalg.norm(b, axis=1), 1e-12)
    for polarity in (1, -1):
        keep = (polarity * r >= MIN_R) & (rms > 1e-5)
        edges = np.flatnonzero(np.diff(np.r_[False, keep, False]))
        for lo, hi in edges.reshape(-1, 2):
            if hi - lo >= MIN_BLOCKS:
                yield ((i+lo*BLOCK)/RATE, (i+hi*BLOCK)/RATE,
                       (j+lo*BLOCK)/RATE, (j+hi*BLOCK)/RATE,
                       round(float(np.median(r[lo:hi])), 5), round(float(min(abs(r[lo:hi]))), 5),
                       1.0, "fixed")


def drift(x, y, start, offset):
    """Test a 4 s window for a small linear speed change near a hash match.

    Estimate delay every 125 ms from 50 ms snippets. Require a robust line
    through at least half the delays, then check the whole resampled window.
    """
    n, radius = RATE // 20, RATE // 16
    end = start + RATE * 4
    if end > len(x):
        return
    points = []
    for i in range(start, end, RATE // 8):
        j = i + offset
        a, b = x[i:i+n], y[j-radius:j+radius+n]
        if len(b) != n + 2*radius:
            continue
        a = a - a.mean()
        norm = np.linalg.norm(a) * np.sqrt(np.correlate(b*b, np.ones(n)))
        r = np.correlate(b, a) / np.maximum(norm, 1e-8)
        k = int(abs(r).argmax())
        if abs(r[k]) > .60:
            points.append((i + n//2, offset + k - radius))
    if len(points) < 16:
        return
    t, lag = np.array(points).T
    ii, jj = np.triu_indices(len(t), k=1)
    slope = np.median((lag[jj]-lag[ii]) / (t[jj]-t[ii]))
    residual = lag - slope*t
    keep = abs(residual - np.median(residual)) < 2  # 0.5 ms
    if keep.sum() < 16:
        return
    slope, intercept = np.polyfit(t[keep], lag[keep], 1)
    if not .0002 <= abs(slope) <= .015:
        return
    positions = (1 + slope) * np.arange(start, end) + intercept
    left, right = int(np.floor(positions[0])), int(np.ceil(positions[-1])) + 1
    if left < 0 or right > len(y):
        return
    warped = np.interp(positions, np.arange(left, right), y[left:right])
    a, b = x[start:end].reshape(-1, BLOCK), warped.reshape(-1, BLOCK)
    if min(a.std(axis=1).min(), b.std(axis=1).min()) < 1e-5:
        return
    r = np.array([np.corrcoef(u, v)[0, 1] for u, v in zip(a, b)])
    median = float(np.median(r))
    if abs(median) >= .75 and min(r * np.sign(median)) >= .50:
        return (start/RATE, end/RATE, round(float(positions[0])/RATE, 6),
                round(float((1+slope)*end + intercept)/RATE, 6),
                round(median, 5), round(float(min(abs(r))), 5),
                round(float(1+slope), 8), "speed_fit")


def matches(tracks):
    seen = set()
    windows = set()
    for a, b, delta, hits in offsets(tracks):
        shift = refine(tracks[a], tracks[b], delta, hits)
        if (a, b, shift) not in seen:
            seen.add((a, b, shift))
            for row in runs(tracks[a], tracks[b], shift):
                yield a, b, *row
        # Revisit the neighborhood of fingerprints, allowing for timing drift.
        for sec in {h*HOP//RATE for h in hits}:
            key = (a, b, sec, round(delta/(RATE/16)))
            if key in windows:
                continue
            windows.add(key)
            row = drift(tracks[a], tracks[b], sec*RATE, delta)
            if row is not None:
                yield a, b, *row


def coverage(rows):
    """Union of screened overlaps on each file's own timeline."""
    intervals = defaultdict(list)
    for a, b, i, j, k, l, *_ in rows:
        intervals[a].append((i, j))
        intervals[b].append((k, l))
    totals = {}
    for key, spans in intervals.items():
        total, last = 0, 0
        for start, stop in sorted(spans):
            total += max(0, stop - max(last, start))
            last = max(last, stop)
        totals[key] = total
    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("data/references"))
    parser.add_argument("--output", type=Path, default=Path("data/analysis/vocal/overlap.csv"))
    parser.add_argument("--extra", action="append", default=[], type=Path,
                        help="Also screen this local field/session/clip.wav relative to --root.")
    parser.add_argument("files", nargs="*", type=Path, help="Optional explicit file list instead of Sierra set")
    args = parser.parse_args()
    paths = args.files or recordings(args.root)
    for rel in args.extra:
        if not (args.root / rel).resolve().is_relative_to((args.root / "field").resolve()):
            parser.error("Expected field/session/clip.wav under --root")
        paths.append(args.root / rel)
    if len(paths) < 2:
        parser.error("Need at least two local audio files")
    rows = sorted(set(matches([decode(p) for p in paths])))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="", encoding="utf-8") as f:
        out = csv.writer(f)
        out.writerow(["file_a", "file_b", "a_start_s", "a_end_s", "b_start_s", "b_end_s",
                      "median_r", "min_abs_r", "seconds_b_per_second_a", "method"])
        for a, b, *row in rows:
            out.writerow([paths[a].as_posix(), paths[b].as_posix(), *row])
    totals = coverage(rows)
    pairs = {row[:2] for row in rows}
    print(f"Matches in {len(totals)}/{len(paths)} files across {len(pairs)} pairs.")
    print(f"{len(rows)} potentially overlapping spans in {args.output}")
    for i, path in enumerate(paths):
        print(f"{totals.get(i, 0):8.3f} s flagged  {path}")


if __name__ == "__main__":
    main()
