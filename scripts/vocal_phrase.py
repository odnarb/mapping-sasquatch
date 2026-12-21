"""Within-reader repeated opening check on two recordings of Little Bear's Day.

Run python scripts/vocal_phrase.py at repository root with original 02..16.mp3
from https://github.com/global-asp/isb-audio/tree/350149eec8a2ececac2c257618d5b6cb1d55cde8
under data/references/controls/haida/{hax,hdn}/ (upstream {code}/0002/mp3/).
Caylie Gnyra, Indigenous Storybooks, CC BY-NC-SA 3.0. Credits in READINGS.
https://creativecommons.org/licenses/by-nc-sa/3.0/
Keep media private. Only within-reading comparisons, never pooled across voices.
Labels are coarse phrase positions. There are no annotated word times or
true phrase-absent examples. Reused anchors and clips make trials dependent.
"""
import hashlib
import json
from itertools import combinations

import numpy as np

from vocal_scan import ROOT, OUT, SR, decode

BASE = ROOT / "controls" / "haida"
DEST = OUT / "segments" / "phrase.json"
IDS = tuple(range(2, 17))
READINGS = dict(hax="Skidegate Haida Immersion Program, read by Roy Jones",
                hdn="Old Massett Haida, translated and read by Jasḵwaan Bedard")
# Listening review BEFORE measurement: in Old Massett, file 13 has the
# repeated opening and 15 has the name later. Retain printed order too.
LABELS = {"hdn_audio": (4, 6, 7, 12, 15), "hdn_print": (4, 6, 7, 12, 13),
          "hax_audio": ()}
FRAME = SR // 50              # 20 ms, no overlap
WIDTH, STEP, BAND = 40, 5, 8  # 0.8 s windows, 0.1 s stride, +/-160 ms warp
OPEN = 10                     # winning start within 200 ms of detected onset


def mel_filters():
    """24 triangular bands spanning 100 to 5500 Hz."""
    f = np.fft.rfftfreq(FRAME, 1 / SR)
    edges = np.geomspace(800, 6200, 26) - 700
    a, b, c = [edges[k:k + 24, None] for k in range(3)]
    return np.maximum(0, np.minimum((f - a) / (b - a), (c - f) / (c - b)))


def features(y):
    """Exclude exterior silence only. Both representations share all starts."""
    frames = np.asarray(y[:len(y)//FRAME*FRAME], dtype=float).reshape(-1, FRAME)
    if len(frames) < WIDTH or not np.isfinite(frames).all():
        raise ValueError("Need finite audio of at least 0.8 s")
    power = (frames**2).mean(axis=1)
    live = power > max(1e-12, power.max() * 10**(-25 / 10))
    runs = np.flatnonzero(live[:-1] & live[1:])
    if not len(runs) or runs[-1] + 2 - runs[0] < WIDTH:
        raise ValueError("Need 0.8 s between sustained activity endpoints")
    starts = np.arange(runs[0], runs[-1] + 3 - WIDTH, STEP)
    idx = starts[:, None] + np.arange(WIDTH)
    fft = np.abs(np.fft.rfft(frames * np.hanning(FRAME)))**2
    bands = (fft @ mel_filters().T)[idx]
    levels = power[idx, None]

    def relative(x, axis):
        log = np.log(np.maximum(x, np.maximum(1e-20, x.max((1, 2), keepdims=True)*1e-6)))
        return log - log.mean(axis=axis, keepdims=True)

    # Window-relative floors; spectral shape suppresses broadband level.
    return starts, {"spectrum": relative(bands, 2), "energy": relative(levels, 1)}


def distances(query, anchors):
    """Batched, endpoint-constrained DTW between windows. Lower is better.

    Squared Euclidean local costs. Double weight on diagonals makes total
    path weight constant, so extra horizontal steps cannot lower weight.
    """
    if query.shape[1:] != anchors.shape[1:] or query.shape[1] != WIDTH:
        raise ValueError("Need compatible windows")
    d = ((query**2).sum(-1)[:, None, :, None] + (anchors**2).sum(-1)[None, :, None, :]
         - 2 * query[:, None] @ anchors.transpose(0, 2, 1)[None, :])
    d = np.maximum(0, d).transpose(2, 3, 0, 1)
    last = np.full((WIDTH + 1, len(query), len(anchors)), np.inf)
    last[0] = 0
    for i in range(WIDTH):
        now = np.full_like(last, np.inf)
        for j in range(max(0, i-BAND), min(WIDTH, i+BAND+1)):
            cost = d[i, j]
            now[j+1] = cost + np.minimum(last[j] + cost, np.minimum(last[j+1], now[j]))
        last = now
    return last[-1] / (2 * WIDTH)


def ranks(margins):
    """Each positive should cost less than each later-name example."""
    if not margins:
        return None
    wins = sum(float(m) > 1e-9 for m in margins)
    ties = sum(abs(float(m)) <= 1e-9 for m in margins)
    return dict(pairs=len(margins), wins=wins, ties=ties,
                concordance=(wins + ties/2)/len(margins))


def evaluate(costs, onset, later, excluded=()):
    """One row per probe window and one column per clip's opening."""
    probes = [i for i in IDS if i not in excluded]
    initial = [i for i in probes if i not in later]
    by_id = {i: j for j, i in enumerate(IDS)}
    rows, margins = [], []
    for i in probes:
        refs = [by_id[k] for k in initial if i != k]
        pooled = np.median(costs[i][:, refs], axis=1)
        if i in initial:
            # Hold the same positive out of BOTH comparisons. All later
            # clips are always excluded from the gallery.
            for j in later:
                margins.append(np.median(costs[j][0, refs]) - pooled[0])
        best = int(pooled.argmin())
        unique = int(np.isclose(pooled, pooled[best], atol=1e-9, rtol=0).sum()) == 1
        eligible = (len(pooled)-1)*STEP > OPEN and unique
        pred = best * STEP <= OPEN if eligible else None
        rows.append(dict(clip=i, expected_initial=i in initial, n_anchors=len(refs),
                         n_windows=len(pooled), onset_s=onset[i]/50,
                         winner_s=(onset[i]+best*STEP)/50 if eligible else None,
                         opening_cost=round(float(pooled[0]), 6),
                         minimum_cost=round(float(pooled[best]), 6),
                         predicted_initial=pred))
    return dict(opening_rank=ranks(margins), initial_n=len(initial), later_n=len(later),
                initial_hits=sum(r["expected_initial"] and r["predicted_initial"] is True for r in rows),
                later_hits=sum(not r["expected_initial"] and r["predicted_initial"] is False for r in rows),
                unavailable=sum(r["predicted_initial"] is None for r in rows), clips=rows)


def repeat_screen(clips, onset):
    """Check for copied openings shifted by up to 200 ms, ignoring polarity."""
    segments = {}
    for i in IDS:
        y = clips[i].astype(float)
        start = onset[i]*FRAME
        segments[i] = y[start:start+WIDTH*FRAME]
    peaks = []
    for i, j in combinations(IDS, 2):
        # The middle 400 ms can be shifted within the other opening.
        x = segments[i][OPEN*FRAME:-OPEN*FRAME]
        y = segments[j]
        x = x - x.mean()
        fft_n = 2**15
        dot = np.fft.irfft(np.fft.rfft(y, fft_n)*np.fft.rfft(x, fft_n).conj())[:len(y)-len(x)+1]
        c, q = np.cumsum(np.r_[0., y]), np.cumsum(np.r_[0., y*y])
        n = len(x)
        var = (q[n:]-q[:-n]) - (c[n:]-c[:-n])**2/n
        corr = np.abs(dot) / np.sqrt(np.maximum(1e-20, var*(x@x)))
        lag = int(corr.argmax()) - OPEN*FRAME + (onset[j]-onset[i])*FRAME
        peaks.append((float(corr.max()), i, j, lag))
    value, i, j, lag = max(peaks)
    return dict(max_abs_r_400ms=round(value, 6), pair=[i, j], lag_samples=lag,
                pairs_above_095=[[i,j] for r,i,j,_ in peaks if r>.95])


def run():
    result = dict(story="Little Bear's Day by Caylie Gnyra, Indigenous Storybooks",
                  license="https://creativecommons.org/licenses/by-nc-sa/3.0/",
                  note="Within-reader position check, no word-level times or absent trials.",
                  recordings={}, tests={})
    for code, credit in READINGS.items():
        paths = {i: BASE/code/f"{i:02d}.mp3" for i in IDS}
        clips = {i: decode(p) for i, p in paths.items()}
        digests = {i: hashlib.sha256(p.read_bytes()).hexdigest() for i, p in paths.items()}
        if len(set(digests.values())) != len(IDS):
            raise ValueError(f"{code} has duplicate files")
        seq = {i: features(y) for i, y in clips.items()}
        onset = {i: int(v[0][0]) for i, v in seq.items()}
        result["recordings"][code] = dict(credit=credit, sha256=digests,
            source=f"https://indigenousstorybooks.ca/stories/{code}/0002/",
            copy_check=repeat_screen(clips, onset))
        suspect = result["recordings"][code]["copy_check"]["pairs_above_095"]
        labels = {k:v for k,v in LABELS.items() if k.startswith(code+"_")}
        for name, later in labels.items():
            # Longer file = predicted later. Counts as a confounding cue.
            result["tests"][name] = dict(duration=ranks([
                len(clips[j])-len(clips[i]) for j in later for i in IDS if i not in later]))
        for kind in ("spectrum", "energy"):
            anchors = np.stack([seq[i][1][kind][0] for i in IDS])
            costs = {i: distances(seq[i][1][kind], anchors) for i in IDS}
            for name, later in labels.items():
                result["tests"][name][kind] = evaluate(costs, onset, later)
            # Exploratory sensitivity after observing a probable reused opening.
            if code == "hax" and suspect:
                drop = {i for pair in suspect for i in pair}
                if len(drop) < len(IDS)-1:
                    stripped = result["tests"].setdefault("hax_posthoc_exclude_reuse", {})
                    stripped[kind] = evaluate(costs, onset, (), drop)
    return result


if __name__ == "__main__":
    report = run()
    DEST.parent.mkdir(parents=True, exist_ok=True)
    DEST.write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf8")
    for key, metrics in report["tests"].items():
        print(key, {k: v if k=="duration" else {a:b for a,b in v.items() if a!="clips"}
                    for k,v in metrics.items()})
    for key, info in report["recordings"].items():
        print(key, info["copy_check"])
