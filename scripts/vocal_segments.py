"""Locate energy peaks and bracket their cores. Nothing here identifies speech.

Run python scripts/vocal_segments.py after vocal_scan, vocal_overlap and
vocal_selfcheck. --fixtures-only needs no audio downloads. --controls adds
private external examples. Never reads the blinded listener session.
Outputs under data/analysis/vocal/segments include Audacity label tracks.
"""
import argparse
import csv
import hashlib
from collections import defaultdict
from pathlib import Path

import numpy as np

from vocal_scan import ROOT, OUT, SR, N, HOP, metrics, decode, csv_out, measure
from vocal_segment_controls import challenge, fixtures, score

DEST = OUT / "segments"
# 30 ms window, 10 ms step. Overlapping high band runs independently.
WIN = 480
TRACKS = {"mid": (200, 4000), "high": (3500, 7400)}
DIPS = (2, 4, 6)


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def envelopes(y):
    if y.ndim != 1 or len(y) < N or not np.isfinite(y).all():
        raise ValueError("Expected finite mono audio at least 64 ms long")
    x = np.lib.stride_tricks.sliding_window_view(y, WIN)[::HOP]
    w = np.hanning(WIN)
    hz = np.fft.rfftfreq(WIN, 1 / SR)
    edges = np.geomspace(200, 4000, 13)
    bands = list(TRACKS.values()) + list(zip(edges, edges[1:]))
    masks = np.array([(hz >= a) & (hz < b) for a, b in bands], dtype=float)
    power = np.zeros((len(x), len(bands)))
    for i in range(0, len(x), 2048):
        chunk = x[i:i + 2048]
        p = np.abs(np.fft.rfft((chunk - chunk.mean(1, keepdims=True)) * w))**2
        power[i:i + len(p)] = (2 / (WIN * (w @ w))) * (p @ masks.T)
    # Smooth in dB. Limit the influence of exact zeros.
    db = 10 * np.log10(power[:, :2] + 1e-10)
    smoothed = {k: np.convolve(np.pad(col, 2, mode="edge"), np.array([1, 2, 3, 2, 1])/9, "valid")
                for k, col in zip(TRACKS, db.T)}
    return smoothed, power[:, 2:]


def spectral_centers(power, threshold=.60):
    """Independent timing check for events masked by adjacent energy.

    How much current energy is missing in the SAME bands on BOTH sides,
    80 ms away? Require 60% and weight by the local level. This response
    also fires on changing noise. It is not an additional syllable count.
    """
    if len(power) <= 16:
        return []
    p = np.zeros_like(power)
    p[1:-1] = (power[:-2] + 2*power[1:-1] + power[2:])/4
    total = p.sum(1)
    frac = np.zeros(len(p))
    shared = np.maximum(p[:-16], p[16:])
    frac[8:-8] = np.maximum(0, p[8:-8]-shared).sum(1) / (total[8:-8]+1e-12)
    value = frac * np.sqrt(total)
    idx = np.flatnonzero((value[1:-1] > value[:-2]) & (value[1:-1] >= value[2:])) + 1
    idx = idx[(frac[idx] >= threshold) & (total[idx] >= 10**-7.5)]
    selected = np.zeros(len(p), bool)
    for i in idx[np.argsort(-value[idx], kind="stable")]:
        if not selected[i-7:i+8].any():
            selected[i] = True
    return [time_s(i) for i in np.flatnonzero(selected)]


def candidates(d, dip_threshold=4):
    """Local maxima at least 6 dB above a moving 10th percentile.

    Require a valley on both sides within 200 ms, stopping at a higher peak.
    Resolve close peaks loudest first, keeping at least 80 ms between centers.
    """
    grid = np.unique(np.r_[np.arange(0, len(d), 25), len(d)-1])
    floor = np.interp(np.arange(len(d)), grid,
                      [np.percentile(d[max(0, i-150):i+151], 10) for i in grid])
    peaks = np.flatnonzero((d[1:-1] > d[:-2]) & (d[1:-1] >= d[2:])) + 1
    valid = peaks[(d[peaks] >= -75) & (d[peaks] >= floor[peaks]+6)]
    taken = np.zeros(len(d), bool)
    result = []
    for i in valid[np.argsort(-d[valid], kind="stable")]:
        if taken[i]:
            continue
        sides = [d[max(i-20, 0):i][::-1], d[i+1:i+21]]
        minima = []
        for side in sides:
            higher = np.flatnonzero(side > d[i])
            minima.append(np.min(side[:higher[0]] if higher.size else side))
        dip = float(d[i] - max(minima))
        if dip >= dip_threshold:
            taken[max(0, i-7):i+8] = True
            result.append((int(i), dip))
    return sorted(result)


def time_s(i):
    return round((i*HOP + WIN/2)/SR, 4)


def cores(d, peaks):
    """Clip each core at a 6 dB drop, an intervening valley or 200 ms."""
    for j, (i, dip) in enumerate(peaks):
        lo = max(0, i-20)
        hi = min(i+20, len(d)-1)
        if j and peaks[j-1][0] >= i-40:
            p = peaks[j-1][0]
            lo = max(lo, p + int(np.argmin(d[p:i+1])))
        if j+1 < len(peaks) and peaks[j+1][0] <= i+40:
            hi = min(hi, i + int(np.argmin(d[i:peaks[j+1][0]+1])))
        left = np.flatnonzero(d[lo:i] <= d[i]-6)
        right = np.flatnonzero(d[i+1:hi+1] <= d[i]-6)
        a = lo + int(left[-1]) if left.size else lo
        b = i + 1 + int(right[0]) if right.size else hi
        yield dict(start_s=time_s(a), center_s=time_s(i), end_s=time_s(b),
                   peak_db=round(float(d[i]), 2), dip_db=round(dip, 3), deep=dip >= DIPS[-1])


def describe(y, events):
    """Three 64 ms frames. Blank pitch = no supported estimate at that point."""
    if not events:
        return
    centers = np.array([round(e["center_s"]*SR) for e in events])
    offsets = centers[:, None] - N//2 + HOP*np.arange(-2, 3, 2)
    good = (offsets >= 0) & (offsets <= len(y)-N)
    frames = np.lib.stride_tricks.sliding_window_view(y, N)
    idx = np.clip(offsets.ravel(), 0, len(frames)-1)
    data = np.vstack([metrics(frames[idx[i:i+256]]) for i in range(0, len(idx), 256)])
    for e, block, mask in zip(events, data.reshape(-1, 3, 5), good):
        f = np.where(mask, block[:, 2], 0.)
        for t, value in zip(("early", "center", "late"), f):
            e[t+"_hz"] = round(float(value), 1) if value else None
        e["periodic"] = bool(f[1])
        e["octave_flag"] = bool(f[0] and f[2] and 1.9 <= max(f[0], f[2])/min(f[0], f[2]) <= 2.1)


def analyze(y):
    """High-only = no default mid peak within 50 ms. Bands may share a source."""
    bands, power = envelopes(y)
    result, counts = {}, {"spectral": spectral_centers(power),
                          "spectral40": spectral_centers(power, .40)}
    for name, d in bands.items():
        peaks = {dip: candidates(d, dip) for dip in DIPS}
        counts[name] = [len(peaks[dip]) for dip in DIPS]
        result[name] = list(cores(d, peaks[4]))
    centers = np.array([e["center_s"] for e in result["mid"]])
    times = np.array(counts["spectral"])
    for e in result["mid"]:
        e["spectral_match"] = bool((abs(times-e["center_s"]) <= .030001).any())
    high_only = [e for e in result["high"] if not (abs(centers-e["center_s"]) <= .050001).any()]
    events = []
    for name, group in [("mid", result["mid"]), ("high_only", high_only)]:
        for e in group:
            e["band"] = name
            events.append(e)
    describe(y, events)
    return sorted(events, key=lambda e: e["center_s"]), counts


def compare(events, other):
    # An 80 ms minimum spacing guarantees uniqueness within 30 ms.
    times = np.array([e["center_s"] for e in other if e["band"] == "mid"])
    for e in events:
        e["other_channel"] = (bool((abs(times - e["center_s"]) <= .030001).any())
                              if e["band"] == "mid" else None)


def masks(out):
    lookup = defaultdict(list)
    for r in rows(out/"overlap.csv"):
        for k in "ab":
            lookup[Path(r["file_"+k])].append((float(r[k+"_start_s"]), float(r[k+"_end_s"])))
    for r in rows(out/"selfcheck.csv"):
        for k in "ab":
            lookup[r["id"]].append((float(r[k+"_start_s"]), float(r[k+"_end_s"])))
    return lookup


def label(events, key, spans):
    for e in events:
        e["id"] = key
        e["replay_flag"] = any(a < e["end_s"] and b > e["start_s"] for a, b in spans)


def report(key, group, y, events, counts):
    mid = [e for e in events if e["band"] == "mid"]
    paired = [e for e in mid if e.get("other_channel") is not None]
    return dict(id=key, group=group, seconds=round(len(y)/SR, 4),
                mid_2db=counts["mid"][0], mid_4db=len(mid), mid_6db=counts["mid"][2],
                periodic_mid=sum(e["periodic"] for e in mid), high_only=len(events)-len(mid),
                spectral=len(counts["spectral"]), both=sum(e["spectral_match"] for e in mid),
                spectral40=len(counts["spectral40"]),
                replay_mid=sum(e["replay_flag"] for e in mid) if group != "control" else None,
                paired_mid=sum(e["other_channel"] for e in paired) if paired else None,
                octave_flags=sum(e["octave_flag"] for e in mid))


def synthetic(cases):
    for key, y, actual in cases:
        events, counts = analyze(y)
        mid = [e for e in events if e["band"] == "mid"]
        stats = score(actual, [e["center_s"] for e in mid])
        del stats["matches"]
        bands, _ = envelopes(y)
        for method, times in [
            ("spectral", counts["spectral"]),
            ("spectral40", counts["spectral40"]),
            ("loose", [time_s(i) for i, _ in candidates(bands["mid"], 2)]),
        ]:
            other = score(actual, times)
            stats.update({method+"_"+k: other[k] for k in ("tp", "fp", "fn", "median_abs_error_ms")})
        yield dict(**report(key, "control", y, events, counts), **stats)


def external():
    # Optional, rights-cleared local research controls only. No network access.
    base = ROOT/"controls"
    if (base/"mzv/words.csv").exists():
        for r in rows(base/"mzv/words.csv"):
            wav = base/"mzv"/Path(r["path"]).name
            if hashlib.md5(wav.read_bytes(), usedforsecurity=False).hexdigest() != wav.stem:
                raise ValueError("Mismatched word recording")
            yield r["form_id"], wav
    for variety in ("hdn", "hax"):
        for path in sorted((base/"haida"/variety).glob("*.mp3")):
            yield variety+"_"+path.stem, path
    for path in sorted((base/"readings").glob("*.ogg")):
        yield "reading_"+path.stem, path
    for path in sorted((OUT/"controls/speech").glob("rate?-??.wav")):
        yield path.stem, path


def stack_check(key, y):
    """Use the existing scan's 64 ms 1:2:4 test on the same channel."""
    values = measure(y)
    return dict(id=key, frames=len(values), periodic=int((values[:, 3] > 0).sum()),
                stacked=int(values[:, 5].sum()), stack_pct=round(100*values[:, 5].mean(), 3))


def spectral_rows(key, counts):
    for method in ("spectral", "spectral40"):
        for t in counts[method]:
            yield dict(id=key, threshold=.60 if method == "spectral" else .40, center_s=t)


def shortlist(events):
    """An unblinded queue for follow-up, never a source or speech label."""
    return [e for e in events if e["band"] == "mid" and e["deep"] and e["spectral_match"]
            and e.get("other_channel") is not False and not e["replay_flag"]]


def run(controls=False, fixtures_only=False):
    DEST.mkdir(exist_ok=True, parents=True)
    csv_out(DEST/"fixtures.csv", list(synthetic(fixtures())))
    csv_out(DEST/"challenge.csv", list(synthetic(challenge())))
    if fixtures_only:
        return
    spans = masks(OUT)
    all_events, summaries, spectral, stacks, review = [], [], [], [], []
    labels = DEST/"labels"
    labels.mkdir(exist_ok=True)
    for row in rows(OUT/"inventory.csv"):
        key = row["id"]
        if not key.replace("_", "").isalnum():
            raise ValueError("Invalid recording ID")
        path = ROOT/row["path"]
        path.resolve().relative_to(ROOT.resolve())
        if hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
            raise ValueError("Stale inventory for "+key)
        channel = int(row["selected_channel"])
        y = decode(path, channel)
        events, counts = analyze(y)
        if int(row["channels"]) == 2:
            compare(events, analyze(decode(path, 1-channel))[0])
        label(events, key, spans[path]+spans[key])
        spectral.extend(spectral_rows(key, counts))
        if row["role"] in {"target", "field"}:
            review.extend(shortlist(events))
            stacks.append(stack_check(key, y))
        summaries.append(report(key, row["role"], y, events, counts))
        all_events.extend(events)
        with (labels/(key+".txt")).open("w", encoding="utf-8") as f:
            for i, e in enumerate(events):
                note = e["band"] + (" replay?" if e["replay_flag"] else "")
                f.write(f"{e['start_s']}\t{e['end_s']}\t{i+1} {note} @{e['center_s']}\n")
    if controls:
        for key, path in external():
            y = decode(path)
            events, counts = analyze(y)
            spectral.extend(spectral_rows(key, counts))
            stacks.append(stack_check(key, y))
            for e in events:
                e["id"] = key
                e["replay_flag"] = None
            summaries.append(report(key, "control", y, events, counts))
            all_events.extend(events)
    csv_out(DEST/"summary.csv", summaries)
    csv_out(DEST/"stacks.csv", stacks, ["id", "frames", "periodic", "stacked", "stack_pct"])
    csv_out(DEST/"spectral.csv", spectral, ["id", "threshold", "center_s"])
    fields = ["id", "band", "start_s", "center_s", "end_s", "peak_db", "dip_db", "deep",
              "periodic", "early_hz", "center_hz", "late_hz", "octave_flag", "other_channel",
              "replay_flag", "spectral_match"]
    csv_out(DEST/"events.csv", all_events, fields)
    csv_out(DEST/"shortlist.csv", review, fields)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--controls", action="store_true")
    parser.add_argument("--fixtures-only", action="store_true")
    run(**vars(parser.parse_args()))
