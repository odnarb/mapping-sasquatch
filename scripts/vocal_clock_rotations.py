"""Correlated clock decoys retaining most adjacent timing gaps.

Run python -B scripts/vocal_clock_rotations.py after vocal_clock_search.py.
Use --alternate for the second channels and --edge for the newer metric.
All 9 x 5 x 7 within-burst cyclic gap rotations include the identity.
Eight reversal orientations also include it. Each candidate repeats the
complete location and rate search. The resulting ranks are descriptive.
Held cues, burst boundaries and gap multisets are shared by every schedule.
"""
import argparse
import hashlib
import itertools
import json

import numpy as np

import vocal_clock_search as clocks
import vocal_clock_edges as edges
from vocal_scan import OUT
from vocal_segments import envelopes
from vocal_short_replays import load_audio, read_csv


def ticks(x, scale):
    """Integer time units at a declared resolution, rejecting off-grid inputs."""
    v = np.asarray(x)*scale
    if not np.isfinite(v).all() or np.any(abs(v-np.rint(v)) > 1e-8):
        raise ValueError("Incompatible clock resolution")
    return np.rint(v).astype(np.int64)


def variant(schedule, choice, reverse=False):
    training = []
    for key, k in zip(clocks.TRAIN, choice, strict=True):
        original = ticks(schedule[key], 100)
        gaps = np.diff(original)
        if reverse:
            changed = gaps[::-1] if k else gaps
        else:
            changed = np.roll(gaps, -k)
        training.extend(original[0]+np.r_[0, np.cumsum(changed)])
    return np.asarray(training)/100


def exact_fit(curves, schedule):
    """Independent centisecond and 1/800 grid arithmetic at half-frame ties."""
    start = schedule["whistle"][0]
    train = np.concatenate([schedule[k] for k in clocks.TRAIN])
    check = np.concatenate([schedule[k] for k in clocks.TEST])
    def offsets(times, rate):
        numerator = (ticks(times,100)-ticks(start,100))*ticks(rate,800)
        # Exact half-frame ties are binary representable after integer multiplication.
        return np.rint(numerator/800).astype(int)
    winner = None
    for rate in clocks.SCALES.ravel():
        span = int(offsets(schedule["tail"][-1], rate))
        shifts = offsets(train, rate)
        for i, curve in enumerate(curves):
            starts = np.arange(21, len(curve)-21-span, clocks.STEP)
            if not len(starts):
                continue
            scores = np.zeros(len(starts), dtype="f")
            for step in shifts:
                scores += curve[starts+step]
            idx = int(np.argmax(scores))
            score = float(scores[idx])/len(train)
            if winner is None or score > winner[0]:
                p = int(starts[idx])
                mean = float(np.mean(curve[p+offsets(check, rate)].astype(float)))
                winner = (score, i, p, float(rate), mean)
    if winner is None:
        raise ValueError("No complete candidate clock")
    return winner


def explore(curves, schedule):
    layouts = [[clocks.grid(curves, schedule, r) for r in family] for family in clocks.SCALES]
    result = dict(exact_identity=exact_fit(curves, schedule))
    for group in ("cyclic", "reverse"):
        sizes = [len(schedule[k])-1 if group == "cyclic" else 2 for k in clocks.TRAIN]
        trials = []
        for shifts in itertools.product(*(range(n) for n in sizes)):
            train = variant(schedule, shifts, group=="reverse")
            best = max(clocks.fit(curves, schedule, train, layouts), key=lambda z:z[0])
            held = clocks.held(curves, schedule, best)
            trials.append(dict(shifts=shifts, best=best,
                               test_score=float(np.mean(sum(held.values(), [])))))
        truth = trials[0]
        result[group] = dict(train_rank=sum(r["best"][0]>=truth["best"][0]-1e-6 for r in trials),
                             test_rank=sum(r["test_score"]>=truth["test_score"]-1e-6 for r in trials),
                             trials=trials)
        print(group, result[group]["train_rank"], result[group]["test_rank"],
              "of", len(trials), flush=True)
    return result


def run(edge, alt):
    schedule = clocks.read_times(clocks.SOURCE)
    edges.spacing(schedule)
    curves, names, hashes = [], [], {}
    for row in read_csv(OUT/"inventory.csv"):
        if float(row["seconds"]) < 35:
            continue
        ch = int(row["selected_channel"]) ^ int(alt and int(row["channels"])==2)
        db = envelopes(load_audio(row, ch))[0]["mid"]
        curves.append(edges.edge_curve(db) if edge else clocks.onset(db))
        names.append((row["id"], ch))
        hashes[row["id"]] = row["sha256"]
    report = explore(curves, schedule)
    report.update(names=names, release_hashes=hashes,
                  schedule_sha256=hashlib.sha256(clocks.SOURCE.read_bytes()).hexdigest(),
                  limits="Descriptive nonindependent schedule perturbations. "
                         "Held cues fixed, no independent validation or p-values.")
    label = ("edge" if edge else "original")+("_alt" if alt else "_selected")
    clocks.DEST.mkdir(parents=True, exist_ok=True)
    (clocks.DEST/f"rotations_{label}.json").write_text(
        json.dumps(report, allow_nan=False)+"\n", encoding="utf8")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--edge", action="store_true")
    p.add_argument("--alternate", action="store_true")
    args = p.parse_args()
    run(args.edge, args.alternate)
