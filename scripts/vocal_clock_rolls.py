"""Paired continuity stress test of the original and sharper onset clocks.

Run after vocal_clock_continuity.py with eight placements, then
OPENBLAS_NUM_THREADS=1 python -B scripts/vocal_clock_rolls.py. The first
block reproduces the original draws, the second uses new carrier rolls,
and the third slows those new rolls to 80 percent before applying gates.
The carrier change slows pitch and speech together. It is not slower
articulation by the original speaker. Credits and limitations are in
vocal_clock_continuity.py. No new speech, labels or media are exported.
"""
import hashlib
import json

import numpy as np

import vocal_clock_continuity as old
import vocal_clock_edges as edge
from vocal_clock_power import localize, scan
from vocal_clock_search import DEST, SOURCE, read_times, onset
from vocal_scan import SR
from vocal_segments import envelopes

BASELINE = DEST/"continuity_8.json"
OUTPUT = DEST/"continuity_edges.json"
BLOCKS = (("first", 0, 1.), ("fresh", 8, 1.), ("slow", 8, .8))


def roll(wave, offset, n, speed):
    if speed <= 0 or speed > 1 or len(wave) < 2:
        raise ValueError("Need a periodic carrier and playback rate in (0,1]")
    if speed == 1.:
        return wave[(offset+np.arange(n)) % len(wave)]
    p = np.arange(n)*speed+offset
    i = np.floor(p).astype(int)
    return wave[i%len(wave)]*(1.-(p-i))+wave[(i+1)%len(wave)]*(p-i)


def design(schedule, carrier, nominal, draw, speed):
    times = np.concatenate(list(schedule.values()))
    rng = np.random.default_rng([old.SEED, draw])
    rate = nominal*rng.uniform(.99, 1.01)
    first = rng.uniform(2., 6.)
    centers = first+(times-times[0])*rate
    offset = int(rng.integers(len(carrier)))
    n = round((centers[-1]+4)*SR)
    x = roll(carrier, offset, n, speed)
    decoy = np.random.default_rng([old.SEED, draw, 2])
    return centers, old.cases(x, schedule, first, rate, decoy)


def reproduce(actual, previous):
    for k in ("best", "fit_rate", "test_score", "alignment_error_s"):
        if abs(actual[k]-previous[k]) > 1e-9:
            raise ValueError("Original clock results changed")
    for k in ("localized", "recovered"):
        if actual[k] != previous[k]:
            raise ValueError("Original power outcome changed")


def run():
    schedule = read_times(SOURCE)
    edge.spacing(schedule)
    base = BASELINE.read_bytes()
    report = json.loads(base)
    if (report["schedule_sha256"] != hashlib.sha256(SOURCE.read_bytes()).hexdigest()
            or report["control_sha256"] != old.SOURCES):
        raise ValueError("Original continuity sources changed")
    lookup = {(r["reader"], r["nominal"], r["draw"], r["case"]):r
              for r in report["records"]}
    curves, _, hashes = edge.corpus(False)
    if hashes != report["release_hashes"]:
        raise ValueError("Different release set")
    floor = scan(curves, schedule)
    registered = report["comparator"][0]
    waves = old.carriers()
    rows = []
    for block, start, speed in BLOCKS:
        for name, carrier in waves.items():
            for nominal in (1., .5):
                for draw in range(start, start+8):
                    centers, trials = design(schedule, carrier, nominal, draw, speed)
                    for label, y in trials:
                        db = envelopes(y)[0]["mid"]
                        original = localize(onset(db), schedule, registered, centers)
                        newer = localize(edge.edge_curve(db), schedule, floor[0], centers)
                        if block == "first":
                            reproduce(original, lookup[name, nominal, draw, label])
                        rows.append(dict(block=block, reader=name, nominal=nominal,
                                         draw=draw, case=label, original=original, edge=newer))
        for k in (*old.GATES, "training_only", "gap_decoy"):
            group = [r for r in rows if r["block"]==block and r["case"]==k]
            print(block, k, [(sum(r[m]["localized"] for r in group),
                              sum(r[m]["recovered"] for r in group))
                             for m in ("original", "edge")], flush=True)
    obj = dict(original_sha256=hashlib.sha256(base).hexdigest(),
               edge_version=edge.version(), edge_comparator=floor,
               original_comparator=report["comparator"], blocks=BLOCKS,
               records=rows, limits="Paired, repeated carriers. Edge metric introduced "
               "after original analysis. Gates model envelope changes only. "
               "Each method has its own selected-channel release maximum.")
    OUTPUT.write_text(json.dumps(obj, allow_nan=False)+"\n", encoding="utf8")


if __name__ == "__main__":
    run()
