"""Chance timing audit for the four-second listening pilot. Prints JSON.

python -B scripts/vocal_null_timing.py
python -B scripts/vocal_null_timing.py first.json second.json --keys private/key-folder

By default only read pre-randomization tables and run synthetic controls. Supply
locked exports and the key folder explicitly to assess listeners. No media,
trial identifiers, listener names or individual times appear in the output.
Primary endpoint: onset F1 at 50 ms. Offset F1 is a separate diagnostic.
No centers are inferred and no score tests words or paired interval identity.
"""
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path

import numpy as np

import vocal_agreement
from vocal_segments import OUT, ROOT, masks, rows

SECOND = 1_000_000  # integer microseconds, avoiding floating-point edge ties
DURATION = 4 * SECOND
TOL = 50_000
STEP = 1000
BLOCKS = (DURATION, 500_000)


def us(value):
    t = float(value)
    if not math.isfinite(t) or t < 0:
        raise ValueError("Invalid time")
    return round(SECOND*t)


def token(path, channel, start, end):
    a, b = us(start), us(end)
    if b-a != DURATION:
        raise ValueError("The rotation protocol requires four-second windows")
    return path, int(channel), a, b


def retain(pool, replay, posthoc):
    """Maximum number of nonoverlapping intervals by earliest finish per file."""
    end = {}
    kept = []
    for key in sorted(pool, key=lambda k: (k[0], k[3], k[1])):
        path, _, a, b = key
        if key in replay or key in posthoc or a < end.get(path, 0):
            continue
        kept.append(key)
        end[path] = b
    return kept


def load_windows(out):
    inventory = {r["path"]: r for r in rows(out/"inventory.csv")}
    events = defaultdict(list)
    for row in rows(out/"segments"/"events.csv"):
        if row["band"] == "mid":
            events[row["id"]].append((us(row["start_s"]), us(row["end_s"])))
    spans = masks(out)
    pool, replay, selected = {}, set(), set()
    for r in rows(out/"listening.csv"):
        key = token(r["path"], r["channel"], r["start_s"], r["end_s"])
        path, channel, a, b = key
        source = inventory[path]
        if (key in pool or channel != int(source["selected_channel"])
                or b > us(source["seconds"])+1000):
            raise ValueError("Duplicate or inconsistent window metadata")
        track = source["id"]
        if any(us(lo) < b and us(hi) > a for lo, hi in spans[ROOT/path]+spans[track]):
            replay.add(key)
        if r["id"].startswith("match_"):
            selected.add(key)
        # Require the entire detector core to be within this presentation.
        pool[key] = [(lo-a, hi-a) for lo, hi in events[track] if a < lo < hi < b]
    if not pool:
        raise ValueError("Empty selection")
    return pool, replay, selected


def coverage(times):
    """Fraction of the clip within tolerance of at least one edge."""
    total = last = 0
    for t in sorted(times):
        stop = min(DURATION, t+TOL)
        total += max(0, stop-max(last, t-TOL))
        last = stop
    return total/DURATION


def geometry(pool, keys):
    result = {"windows": len(keys), "full_cores": sum(len(pool[k]) for k in keys)}
    for i, name in enumerate(("onsets", "offsets")):
        fractions = [coverage(m[i] for m in pool[k]) for k in keys]
        result[name] = dict(mean_coverage=sum(fractions)/len(keys) if keys else None,
                            maximum_coverage=max(fractions, default=None))
    return result


def hits(x, y):
    """Maximum cardinality one-to-one matches of sorted point lists."""
    i = j = total = 0
    while i < len(x) and j < len(y):
        delta = x[i]-y[j]
        if abs(delta) <= TOL:
            total += 1
            i += 1
            j += 1
        elif delta < 0:
            i += 1
        else:
            j += 1
    return total


def rotation_counts(pairs, block):
    """Rotate right-hand points within each block. Phase 0 is observed.

    Apply the same phase to every block and every clip. Each block's density
    and cyclic spacing are fixed. Match using linear clip time, never across
    opposite ends of a clip. Only one endpoint type is assessed at a time.
    """
    if block not in BLOCKS:
        raise ValueError("Bad rotation period")
    phases = np.arange(0, block, STEP, dtype=np.int64)
    counts = np.zeros(len(phases), dtype=np.int64)
    for x, y in pairs:
        if not x or not y:
            continue
        t = np.array(y, dtype=np.int64)
        shifted = t-t % block + (t + phases[:, None]) % block
        shifted.sort(axis=1)
        counts += np.fromiter((hits(x, z.tolist()) for z in shifted), np.int64, len(phases))
    return counts


def endpoint(pairs):
    pairs = [(sorted(a), sorted(b)) for a, b in pairs]
    if any(not 0 <= v < DURATION for p in pairs for s in p for v in s):
        raise ValueError("Endpoints must lie inside the clip")
    left, right = (sum(len(p[i]) for p in pairs) for i in (0, 1))
    seen = sum(hits(a, b) for a, b in pairs)
    result = dict(windows=len(pairs), left_marks=left, right_marks=right,
                  matched=seen, f1=2*seen/(left+right) if left+right else None)
    if not left or not right:
        return result
    for block in BLOCKS:
        counts = rotation_counts(pairs, block)
        if counts[0] != seen:
            raise ValueError("Identity phase mismatch")
        f1 = 2*counts/(left+right)
        result[f"rotation_{block//1000}ms"] = dict(
            phases=len(counts), mean_f1=float(f1.mean()),
            p95_f1=float(np.quantile(f1, .95, method="higher")),
            fraction_at_least_observed=float(np.mean(counts >= seen)))
    return result


def compare(left, right, keys):
    # Only complete interior intervals have both observable edges. A blank
    # optional annotation is missing data, never an explicit silence label.
    chosen = [k for k in keys if k in left and k in right]
    results = {}
    for i, name in enumerate(("onsets", "offsets")):
        results[name] = endpoint([([m[i] for m in left[k]], [m[i] for m in right[k]])
                                  for k in chosen])
    return results


def annotated(first, eligible):
    usable, stats, seen = {}, defaultdict(int), set()
    for info, answer in first.items():
        key = token(*info)
        if key not in eligible:
            continue
        if key in seen:
            raise ValueError("Duplicate normalized trial")
        seen.add(key)
        stats["available"] += 1
        if not all(answer[q] for q in vocal_agreement.QUESTIONS):
            stats["incomplete"] += 1
            continue
        marks = []
        for mark in answer["marks"]:
            if mark["unit"] == "?":
                stats["uncertain_marks"] += 1
                continue
            if mark["unit"] not in ("A", "B", "C", "D"):
                raise ValueError("Unexpected unit")
            start, end = us(mark["start_s"]), us(mark["end_s"])
            if not 0 < start < end < DURATION:
                stats["clipped_marks"] += 1
                continue
            marks.append((start, end))
        if marks:
            usable[key] = sorted(marks)
        else:
            stats["no_usable_marks"] += 1
    stats["used"] = len(usable)
    return usable, dict(stats)


def controls():
    """Synthetic points only. Shared activity can fool global rotations."""
    rng = np.random.default_rng(91279)

    def draw():
        return rng.integers(50_000, DURATION-50_000, size=10).tolist()

    def burst():
        return rng.integers(SECOND, SECOND+500_000, size=5).tolist()

    x = [draw() for _ in range(16)]
    jitter = [(a, [int(t+rng.integers(-20_000, 20_001)) for t in a]) for a in x]
    common = list(range(50_000, DURATION, 100_000))
    return dict(jitter_20ms=endpoint(jitter), independent=endpoint([(a, draw()) for a in x]),
                shared_activity=endpoint([(burst(), burst()) for _ in x]),
                offset_clock=endpoint([(common, [t+40_000 for t in common])]))


def run(out, files=(), keys=None, other_keys=None):
    pool, replay, selected = load_windows(out)
    primary = retain(pool, replay, selected)
    all_clear = retain(pool, replay, set())
    report = dict(tolerance_ms=TOL//1000, windows=len(pool), known_replay=len(replay),
                  selected_match_windows=len(selected), replay_and_match=len(replay & selected),
                  before_filtering=geometry(pool, pool), primary=geometry(pool, primary),
                  including_selected=geometry(pool, all_clear), synthetic_points=controls(),
                  scope="First exposures. Confident interior intervals in fully answered windows. "
                        "Rotate the right series at 1 ms steps. Rank fractions are descriptive, "
                        "not p-values. Masks may miss edits. No inference to independent recordings.")
    if not files:
        return report
    if len(files) > 2 or not keys:
        raise ValueError("Supply one or two locked exports and their key directory")
    reviews = []
    for i, path in enumerate(files):
        first, repeats = vocal_agreement.read(path, other_keys if i and other_keys else keys)
        marks, stats = annotated(first, set(primary))
        if not stats.get("available"):
            raise ValueError("Review does not cover any eligible source windows")
        stats["repeats_ignored"] = len(repeats)
        stats["first_exposures"] = len(first)
        reviews.append(marks)
        report[f"review_{i+1}"] = dict(eligibility=stats, versus_machine=compare(marks, pool, primary))
    if len(reviews) == 2:
        if reviews[0] and reviews[0] == reviews[1]:
            raise ValueError("Identical usable intervals, check reviewer independence")
        report["between_reviewers"] = compare(*reviews, primary)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", type=Path, nargs="*")
    parser.add_argument("--out", type=Path, default=OUT, help="Existing analysis table folder")
    parser.add_argument("--keys", type=Path)
    parser.add_argument("--other-keys", type=Path)
    args = parser.parse_args()
    print(json.dumps(run(**vars(args)), indent=2, allow_nan=False))
