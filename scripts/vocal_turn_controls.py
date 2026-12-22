"""Known-speaker timing reference with per-meeting, per-track shift controls.

Input is a private four-column timing extract (Participant,Start,End,Duration)
from Braley & Murray's English GAP Corpus, CC BY-NC 4.0, provenance alongside
the local extract. Pass --csv for another compatible timing extract. Requires
speaker IDs of the form meeting.localVoice.ordinal. Uses no dialogue text.
All pairs of different speakers are counted, not inferred question/answer pairs.
Time resolution is 100 ms. The recorded end and start supersede rounded duration.
"""
import argparse
from collections import defaultdict
import csv
from decimal import Decimal
from itertools import combinations
import json
from pathlib import Path

import numpy as np
from vocal_scan import ROOT, OUT

DEFAULT = ROOT / "controls/timing/gap/gap_timing.csv"
METRICS = ("post", "pre", "tied", "post_minus_pre", "near_start", "occupied_pairs")
# Counts per annotated interval, except pairwise activity overlap per clock tick.
# The pre/post windows are identical in width and exclude ties.
WIDTH = 5


def tick(stamp):
    m, s = stamp.strip().split(":")
    t = Decimal(s) * 10
    if int(m) < 0 or not (0 <= t < 600) or t != t.to_integral_value():
        raise ValueError("Expected nonnegative minutes:seconds at 0.1 s resolution")
    return int(m) * 600 + int(t)


def read(path):
    groups = defaultdict(list)
    omitted = inconsistent = 0
    seen = set()
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            key = row["Participant"]
            if key in seen:
                raise ValueError("Duplicate event ID")
            seen.add(key)
            meeting, speaker, _ = key.split(".")
            start, end = tick(row["Start"]), tick(row["End"])
            inconsistent += end - start != tick(row["Duration"])
            if start > end:
                raise ValueError("Negative span")
            if end > start:
                groups[int(meeting)].append((start, end, speaker))
            else:
                omitted += 1
    return {i: sorted(v) for i, v in groups.items()}, {
        "rows": len(seen), "zero_span": omitted, "duration_disagrees": inconsistent}


def tracks(events):
    """Returns counts at starts and ends, and the union of [start,end) per speaker."""
    labels = sorted({v for _, _, v in events})
    n = 1 + max(b for _, b, _ in events)
    if len(labels) < 2 or n <= 2 * WIDTH + 1:
        raise ValueError("Need >=2 speakers and a record longer than the lag window")
    x = np.zeros((len(labels), 3, n))
    for a, b, v in events:
        if a < 0 or b <= a:
            raise ValueError("Invalid interval")
        i = labels.index(v)
        x[i, 0, a] += 1
        x[i, 1, b] += 1
        x[i, 2, a:b] = 1
    return x


def pair_lookup(x):
    """Precompute all simultaneous rotations of each pair by exact cyclic correlation."""
    n = x.shape[-1]
    f = np.fft.rfft(x)
    pairs = list(combinations(range(len(x)), 2))
    # For relative shift d = shift_i - shift_j, counting j after i at lag h
    # uses sum_t end_i[t] start_j[t+d+h]. Reverse direction uses -d.
    i, j = np.array(pairs).T
    lin = np.array([f[i, 1], f[j, 1], f[i, 0], f[i, 2]])
    rin = np.array([f[j, 0], f[i, 0], f[j, 0], f[j, 2]])
    ij, ji, onset, occ = np.rint(np.fft.irfft(lin.conj() * rin, n=n)).astype(np.int64)
    rev = (-np.arange(n)) % n

    def window(c, sign):
        return sum(np.roll(c, -sign * h, axis=-1) for h in range(1, WIDTH + 1))

    post = window(ij, 1) + window(ji, 1)[:, rev]
    pre = window(ij, -1) + window(ji, -1)[:, rev]
    same = ij + ji[:, rev]
    # Count each close pair of starts once, including exact ties.
    near = window(onset, 1) + window(onset, -1) + onset
    scale = np.array([x[:, 0].sum()] * 5 + [n])
    return i, j, np.stack([post, pre, same, post-pre, near, occ], axis=-1) / scale


def compare(x, draws, rng):
    """Simultaneous independent track rotations retain every within-track gap.

    Short shifts by +/- 5 s per track are a local sensitivity check only.
    The whole record and its endpoints form a ring for both actual and null.
    """
    i, j, table = pair_lookup(x)
    n = x.shape[-1]
    result = {}
    for name, low, high in (("whole", 0, n), ("nearby", -50, 51)):
        shifts = rng.integers(low, high, (draws, len(x)))
        result[name] = table[np.arange(len(i)), (shifts[:, i] - shifts[:, j]) % n].sum(axis=1)
    return table[:, 0].sum(axis=0), result, table.mean(axis=1).sum(axis=0)


def signed_counts(events):
    """Linear, no wrap. Independent counting implementation for endpoint sensitivity."""
    total = np.zeros(3, dtype=int)
    for voice in sorted({v for _, _, v in events}):
        ends = np.array([b for a, b, v in events if v == voice])
        other = np.sort([a for a, b, v in events if v != voice])
        lo, mid, right, hi = [np.searchsorted(other, ends+k) for k in (-WIDTH, 0, 1, WIDTH+1)]
        total += [sum(hi-right), sum(mid-lo), sum(right-mid)]
    return total


def summarize(groups, draws=9999, seed=712361):
    if draws < 1 or not groups:
        raise ValueError("Positive number of draws and meetings required")
    rng = np.random.default_rng(seed)
    obs, exact, linear, nulls, rows = [], [], [], defaultdict(list), []
    for key, events in sorted(groups.items()):
        x = tracks(events)
        actual, null, avg = compare(x, draws, rng)
        counts = signed_counts(events)
        linear.append(counts)
        rows.append(dict(meeting=key, speakers=len(x), annotations=len(events),
                         linear_post_pre_tied=counts.tolist(), rates=actual.tolist(),
                         rotation_expectation=avg.tolist()))
        obs.append(actual)
        exact.append(avg)
        for name, trials in null.items():
            nulls[name].append(trials)
    obs, exact, linear = map(np.array, (obs, exact, linear))
    report = {"metrics": METRICS, "seed": seed, "draws": draws, "meetings": rows,
              "linear_pooled_counts": linear.sum(axis=0).tolist(),
              "wrap_extra_counts": (np.rint(obs[:, :3] * np.array([r["annotations"] for r in rows])[:, None]).sum(axis=0)-linear.sum(axis=0)).astype(int).tolist(),
              "method": "Equal meetings. Circular lags +/-0.1..0.5 s. Quantized ties separate. Pair occupancy per tick, all other counts per interval. Upper ranks descriptive."}
    ids = np.array(sorted(groups))
    for cohort, mask in (("all", ids >= min(ids)), ("odd", ids % 2 == 1), ("even", ids % 2 == 0)):
        if not mask.any():
            continue
        observed = obs[mask].mean(axis=0)
        block = {"n": int(mask.sum()), "observed": observed.tolist(),
                 "expected_exact": exact[mask].mean(axis=0).tolist(),
                 "meetings_above_expectation": (obs[mask] > exact[mask] + 1e-12).sum(axis=0).tolist()}
        for name, batches in nulls.items():
            trials = np.array(batches)[mask].mean(axis=0)
            block[name] = dict(mean=trials.mean(axis=0).tolist(),
                               central95=np.quantile(trials, [.025, .975], axis=0).tolist(),
                               upper_rank=(1+(trials >= observed-1e-12).sum(axis=0)).tolist(),
                               lower_rank=(1+(trials <= observed+1e-12).sum(axis=0)).tolist())
        report[cohort] = block
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, default=DEFAULT)
    parser.add_argument("--draws", type=int, default=9999)
    parser.add_argument("--seed", type=int, default=712361)
    parser.add_argument("--output", type=Path, default=OUT / "timing" / "turn_controls.json")
    args = parser.parse_args()
    data, info = read(args.csv)
    results = summarize(data, args.draws, args.seed)
    results["input_check"] = info
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(json.dumps(results, indent=2)+"\n", encoding="utf8")
    print(info, results["metrics"], results["linear_pooled_counts"], results["wrap_extra_counts"])
    for k in ("all", "odd", "even"):
        if k in results:
            print(k, "observed", np.round(results[k]["observed"], 4),
                  "whole expectation", np.round(results[k]["expected_exact"], 4),
                  "nearby expectation", np.round(results[k]["nearby"]["mean"], 4))
