"""Post-hoc timing identifiability check for the planted digit clocks.

Run python -B scripts/vocal_clock_ties.py with OPENBLAS_NUM_THREADS=1.
Do not replace original search outcomes with best-possible errors. Those
errors use the true planted endpoints. Median coordinates of a plateau
may not be realizable on the clock grid. They diagnose ambiguity only.
"""
import argparse
import hashlib
import json

import numpy as np

from vocal_clock_power import SEED, carrier, stimulus, scan
from vocal_clock_search import DEST, SOURCE, SCALES, STEP, TRAIN, grid, onset, read_times
from vocal_digits import BASE, inventory
from vocal_segments import envelopes

CASES = ("clean", "jitter40", "jitter100", "noise12")
TOL = 1e-6


def plateau(curve, stamps, scales=SCALES):
    """All training-optimal endpoints within TOL, in original search order."""
    start = stamps["whistle"][0]
    extent = stamps["tail"][-1]-start
    train = np.concatenate([stamps[k] for k in TRAIN])
    peaks = []
    for rate in np.ravel(scales):
        layout = grid([curve], stamps, rate)
        if not layout:
            continue
        n = layout[0][1]
        positions = 21+STEP*np.arange(n)
        scores = np.zeros(n, dtype=np.float32)
        for offset in np.rint((train-start)*rate*100).astype(int):
            scores += curve[positions+offset]
        scores = scores.astype(float)/len(train)
        close = scores >= scores.max()-TOL
        first = (positions[close]+1.5)*.01
        peaks.append(np.column_stack((scores[close], first, first+extent*rate)))
    if not peaks:
        raise ValueError("No complete schedule fits")
    peaks = np.concatenate(peaks)
    return peaks[peaks[:,0] >= peaks[:,0].max()-TOL]


def describe(peaks, truth):
    """Compare the original maximizer to the endpoints of the optimum set."""
    endpoints = peaks[:, 1:]
    idx = int(np.argmax(peaks[:, 0]))
    bias = endpoints-np.asarray(truth)
    errors = np.max(np.abs(bias), axis=1)
    return dict(score=float(peaks[idx, 0]), count=len(peaks),
                width_s=np.ptp(endpoints, axis=0).tolist(),
                chosen_bias_s=bias[idx].tolist(),
                chosen_error_s=float(errors[idx]),
                median_error_s=float(np.max(np.abs(np.median(bias, axis=0)))),
                oracle_min_error_s=float(errors.min()),
                oracle_max_error_s=float(errors.max()))


def run(count):
    if count < 1:
        raise ValueError("Need at least one trial")
    schedule = read_times(SOURCE)
    _, (x,a) = inventory(BASE)
    voices = [[carrier(w) for w in x[10*i:10*i+10]+a[10*i:10*i+10]] for i in range(6)]
    records = []
    for i in range(count):
        for nominal in (1., .5):
            for label, y, centers, rate in stimulus(voices, schedule, i, nominal):
                if label not in CASES:
                    continue
                curve = onset(envelopes(y)[0]["mid"])
                peaks = plateau(curve, schedule)
                truth = centers[[0, -1]]
                result = describe(peaks, truth)
                # Confirm the independent sweep recovers the registered choice.
                best = scan([curve], schedule)
                predicted = (best[2]+1.5)*.01
                if (abs(best[0]-result["score"]) > 1e-10 or
                        abs(predicted-truth[0]-result["chosen_bias_s"][0]) > 1e-10):
                    raise ValueError("Registered and independently reconstructed fit differ")
                records.append(dict(draw=i, nominal=nominal, rate=rate, case=label, **result))
        if (i+1)%24 == 0:
            print("Completed", i+1, "trials", flush=True)
    for nominal in (1., .5):
        for label in CASES:
            block = [r for r in records if r["nominal"] == nominal and r["case"] == label]
            fields = ("chosen_error_s", "median_error_s", "oracle_min_error_s", "oracle_max_error_s")
            print(nominal, label, "ties", sum(r["count"]>1 for r in block),
                  "within 150 ms", [sum(r[k]<=.15 for r in block) for k in fields])
    obj = dict(seed=SEED, draws=count, tolerance=TOL, records=records,
               schedule_sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
               limits="Exploratory identifiability diagnostic on the original artificial "
                      "digit trains. Oracle and plateau summaries are not detector outcomes.")
    DEST.mkdir(parents=True, exist_ok=True)
    (DEST/f"ties_{count}.json").write_text(json.dumps(obj, allow_nan=False)+"\n", encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=120)
    run(parser.parse_args().trials)
