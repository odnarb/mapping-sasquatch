"""Exploratory comparison of short spectral patterns. No transcript, ML or attribution.

Run after vocal_scan.py and vocal_overlap.py. Compare the best match in two
entire tracks with the best matches after temporal block reordering. This is
a sensitivity check, not a randomization p-value. The windows overlap and
the null disrupts natural continuity. Peaks may be edits, people or noise.
"""
import csv
import itertools
import json

import numpy as np

from vocal_scan import SR, ROOT, OUT, decode, csv_out

SIZE = 12  # 12 x 100 ms = 1.2 s
EDGES = np.unique(np.round(np.geomspace(3, 101, 19)).astype(int)) * 50


def descriptors(y):
    """20 ms spectra, pooled to 100 ms. Remove fixed color and broadband gain."""
    n = len(y) // (SR // 10)
    if n < SIZE:
        raise ValueError("Need 1.2 s")
    frames = y[:n*(SR//10)].reshape(n, 5, SR//50)
    db = 10*np.log10(1e-12 + np.mean(frames**2, axis=(1, 2)))
    power = np.abs(np.fft.rfft(frames * np.hanning(SR//50)))**2
    bands = EDGES // 50
    spec = np.column_stack([power[:, :, a:b].mean(axis=(1, 2)) for a, b in zip(bands, bands[1:])])
    spec = 10*np.log10(spec + 1e-8)
    x = np.lib.stride_tricks.sliding_window_view(spec, SIZE, axis=0).transpose(0, 2, 1).copy()
    x -= x.mean(axis=1, keepdims=True)
    x -= x.mean(axis=2, keepdims=True)
    # Reject long quiet runs, stationary signals and dropouts.
    levels = np.lib.stride_tricks.sliding_window_view(db, SIZE)
    use = ((levels.min(axis=1) > -65) & (levels.max(axis=1) > np.median(db) + 3)
           & (x.std(axis=(1, 2)) > 2))
    x = x[use]
    x /= np.maximum(1e-10, np.linalg.norm(x, axis=(1, 2), keepdims=True))
    return np.flatnonzero(use) / 10, x.astype("f")


def screen(track, spans):
    times, x = track
    ok = np.ones(len(times), bool)
    for start, end in spans:
        ok &= (times >= end) | (times + SIZE/10 <= start)
    return times[ok], x[ok]


def high_only(x):
    """Recenter and normalize again after excluding the lower bands."""
    upper = x[..., EDGES[:-1] >= 500].copy()
    upper -= upper.mean(axis=-1, keepdims=True)
    return upper / np.maximum(1e-10, np.linalg.norm(upper, axis=(-2, -1), keepdims=True))


def compare(left, right):
    a, x = left
    b, y = right
    if min(len(a), len(b)) == 0:
        return {"windows": [len(a), len(b)], "status": "insufficient coverage"}
    X = x.reshape(len(a), -1)
    result = {"windows": [len(a), len(b)], "pairs": len(a)*len(b)}
    scores = []
    # All 24 orders of four 300 ms blocks, with the original order first.
    for order in itertools.permutations(range(4)):
        index = np.arange(SIZE).reshape(4, 3)[list(order)].ravel()
        similarity = X @ y[:, index].reshape(len(b), -1).T
        scores.append(round(float(similarity.max()), 5))
        if len(scores) == 1:
            i, j = np.unravel_index(similarity.argmax(), similarity.shape)
            high_a, high_b = high_only(x), high_only(y)
            score = (high_a[i]*high_b[j]).sum()
            high_scores = high_a.reshape(len(a), -1) @ high_b.reshape(len(b), -1).T
            result.update(low_band_dot=round(float((x[i]*y[j])[:, EDGES[:-1] < 500].sum()), 5),
                          above_500_same_pair=round(float(score), 5),
                          above_500_fraction_higher=round(float((high_scores > score + 1e-6).mean()), 6))
            top = []
            for _ in range(4):
                i, j = np.unravel_index(similarity.argmax(), similarity.shape)
                if similarity[i, j] < -1:
                    break
                top.append(dict(a_s=float(a[i]), b_s=float(b[j]), cosine=round(float(similarity[i,j]), 5)))
                # Avoid presenting nearly identical neighboring peaks repeatedly.
                similarity[abs(a-a[i]) < 1.2, :] = -2
                similarity[:, abs(b-b[j]) < 1.2] = -2
            result["review"] = top
    result.update(original_max=scores[0], reordered_at_least_as_high=sum(s >= scores[0] for s in scores[1:]),
                  reordered_maxima=scores[1:])
    return result


def main():
    with (OUT/"inventory.csv").open(encoding="utf-8") as f:
        inventory = {row["id"]: row for row in csv.DictReader(f)}
    with (OUT/"overlap.csv").open(encoding="utf-8") as f:
        overlaps = list(csv.DictReader(f))
    tracks, masked, report = {}, {}, {}
    ids = {f"{i:02d}":f"v2_{i:02d}_mp3" for i in (5, 9, 6, 4)}
    fields = [k for k,v in inventory.items() if v["role"] == "field"]
    ids.update({k:k for k in fields})
    for i, uid in ids.items():
        meta = inventory[uid]
        file = ROOT / meta["path"]
        y = decode(file, meta["selected_channel"])
        tracks[i] = descriptors(y)
        spans = [(float(r[k+"_start_s"]), float(r[k+"_end_s"])) for r in overlaps
                 for k in ("a", "b") if r["file_"+k] == file.as_posix()]
        masked[i] = screen(tracks[i], spans)
    checks = [("05", j) for j in ("09", "06", "04")] + [(s, f) for s in ("05", "09", "04") for f in fields]
    for i, j in checks:
        for key, collection in (("all", tracks), ("exclude_detected_reuse", masked)):
            pair = f"{i}_vs_{j}_{key}"
            report[pair] = compare(collection[i], collection[j])
            print(pair, {k:v for k,v in report[pair].items() if k != "reordered_maxima"})
    (OUT/"patterns.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    # Build a second list so the blind pilot can include the screened pairs in context.
    with (OUT/"windows.csv").open(encoding="utf8") as f:
        windows = list(csv.DictReader(f))
    for i, j in checks:
        if i == "04" or j in ("04", "06"):
            continue
        review = report[f"{i}_vs_{j}_exclude_detected_reuse"].get("review")
        if not review:
            continue
        for code, t in [(i, review[0]["a_s"]), (j, review[0]["b_s"])]:
            meta = inventory[ids[code]]
            if any(r["path"] == meta["path"] and float(r["start_s"]) <= t and
                   float(r["end_s"]) >= t + SIZE/10 for r in windows):
                continue
            duration = float(meta["seconds"])
            start = round(max(0., min(duration-4, t-1.4)), 3)
            windows.append(dict(id=f"match_{len(windows)}", path=meta["path"], role="comparison",
                                start_s=start, end_s=round(min(duration, start+4), 3),
                                channel=meta["selected_channel"]))
    csv_out(OUT/"listening.csv", windows)


if __name__ == "__main__":
    main()
