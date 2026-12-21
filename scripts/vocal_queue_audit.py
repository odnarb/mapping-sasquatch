"""Check what the actual review queue retains and what its context includes.

Run python -B scripts/vocal_queue_audit.py after vocal_segments.py.
Uses the saved queue, durations and replay masks. No listener data or audio
files are read. The synthetic check measures timing before context filtering.
"""
from collections import Counter, defaultdict
import json
import math

from vocal_segment_controls import challenge, fixtures, score
from vocal_segments import OUT, ROOT, analyze, label, masks, rows, shortlist


def retention(cases):
    """Run the actual mono queue rules, with neither copies nor a second channel."""
    for name, audio, expected in cases:
        events, _ = analyze(audio)
        label(events, name, [])
        times = [e["center_s"] for e in shortlist(events)]
        result = score(expected, times, tolerance_s=.05)
        yield name, dict(clips=1, expected=len(expected), retained=len(times),
                         hits=result["tp"], missed=result["fn"], extra=result["fp"])


def controls():
    by_gap, total = defaultdict(Counter), Counter()
    for name, stats in retention(challenge()):
        by_gap[name.split("_")[1]].update(stats)
        total.update(stats)
    return dict(challenge_ms=dict(by_gap), challenge_total=total,
                development=dict(retention(fixtures())))


def audit_track(centers, duration, spans):
    """Check half-open intervals on one file clock, keeping even rejected rows.

    Round to the microsecond precision of the overlap tables before testing
    edge equality. Touching endpoints do not count as shared material.
    """
    centers = sorted(centers)
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("Bad track duration")
    if any(not 0 <= t < duration for t in centers) or len(centers) != len(set(centers)):
        raise ValueError("Invalid or repeated center")
    if any(not math.isfinite(a) or not math.isfinite(b) or b <= a for a, b in spans):
        raise ValueError("Bad replay span")
    spans = [(round(a, 6), round(b, 6)) for a, b in spans]
    windows = []
    group, last_end = 0, None
    for t in centers:
        a, b = round(t-.4, 6), round(t+.4, 6)
        edge = a < 0 or b > duration
        replay = any(lo < b and hi > a for lo, hi in spans)
        if last_end is None or a >= last_end:
            group += 1
        # Group transitively overlapping windows before any exclusions.
        windows.append(dict(center_s=t, start_s=a, end_s=b, edge=edge,
                            replay=replay, passes_mask=not (edge or replay),
                            overlap_group=group))
        last_end = b
    sizes = Counter(w["overlap_group"] for w in windows)
    for w in windows:
        w["shares_samples"] = sizes[w["overlap_group"]] > 1
    return dict(queued=len(windows), edge=sum(w["edge"] for w in windows),
                replay=sum(w["replay"] for w in windows),
                passes_mask=sum(w["passes_mask"] for w in windows),
                shares_samples=sum(w["shares_samples"] for w in windows),
                overlap_groups=group, windows=windows)


def field(out):
    folder = out/"segments"
    inventory = {r["id"]: r for r in rows(out/"inventory.csv")}
    durations = {r["id"]: float(r["seconds"]) for r in rows(folder/"summary.csv")}
    spans = masks(out)
    centers = defaultdict(list)
    for r in rows(folder/"shortlist.csv"):
        key = r["id"]
        if key not in durations or inventory.get(key, {}).get("role") not in ("target", "field"):
            raise ValueError("Queue inconsistent with inventory or summary")
        centers[key].append(float(r["center_s"]))
    tracks, totals = {}, Counter()
    for key, times in sorted(centers.items()):
        path = ROOT/inventory[key]["path"]
        report = audit_track(times, durations[key], spans[path]+spans[key])
        tracks[key] = report
        totals.update({k: v for k, v in report.items() if k != "windows"})
    return dict(tracks=tracks, totals=totals)


def run(out=OUT):
    report = dict(
        method="Mono synthetic shortlist timing within 50 ms. Separately test 800 ms "
               "centered field windows against both sides of known replay intervals.",
        limitations=[
            "Missed peaks can leave artificial gaps. A missing peak does not imply silence.",
            "Simultaneous callers or other sounds can overlap within a retained window.",
            "Non-speech hits count only as correctly timed pulses. They do not establish speech.",
            "A passed mask cannot rule out unrecognized edits. Groups share a file clock and "
            "identify overlapping samples only. Distinct groups can still be dependent.",
        ],
        controls=controls(), field=field(out))
    path = out/"segments"/"queue_audit.json"
    path.write_text(json.dumps(report, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    result = run()
    print(result["controls"]["challenge_total"])
    print(result["field"]["totals"])
