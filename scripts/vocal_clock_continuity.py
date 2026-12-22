"""Timing sensitivity to envelope changes over continuous modern readings.

Run with OPENBLAS_NUM_THREADS=1 and python -B scripts/vocal_clock_continuity.py
after preparing the external timestamp schedule and release inventory.
Local CC BY-SA 4.0 speech sources, https://creativecommons.org/licenses/by-sa/4.0/
Erutuon, Aeneid 1.1-4 (2014), and Clásicos sonados, Me llamo Nadie (2015).
See controls/readings/provenance.txt for source URLs and recording credits.
These are modern performances, used only as natural acoustic carriers.
No correspondence between timestamps and words is assumed or created.
Amplitudes are gated in memory, no audio is written. Repeated trials use
the same two recordings, not independent speakers or language evidence.
"""
import argparse
import hashlib
import json

import numpy as np

from vocal_clock_power import localize, scan
from vocal_clock_search import DEST, SOURCE, TRAIN, read_times, shuffle_gaps, onset
from vocal_scan import OUT, ROOT, SR, decode
from vocal_segments import envelopes
from vocal_short_replays import load_audio, read_csv

SOURCES = {
    "latin": "4e1f26e5bc07bc67a79c77025a8553e3fa27b2b282da0149f855a47bfc363e5b",
    "greek": "8f5fe8c6580b8bb130d89c9c9cf5588974ce688f7ce9f488ceaf3ee2da65efda",
}
SEED = 72961221
# dB attenuation outside a gate, attack seconds, sustain seconds
GATES = {
    "quiet_edges": (60, .005, .1),
    "moderate": (12, .005, .1),
    "shallow": (6, .005, .1),
    "gradual": (12, .24, .1),
    "sustained": (12, .005, .60),
    "gradual_sustained": (12, .24, .60),
    "continuous": (0, .005, .1),
}


def carriers():
    result = {}
    for name, digest in SOURCES.items():
        path = ROOT/"controls"/"readings"/(name+".ogg")
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError("Unexpected control recording")
        x = decode(path).astype(float)
        x -= x.mean()
        x *= .07/np.sqrt(np.mean(x*x))
        # Equal-power 100 ms joins for wraparound sampling.
        n = SR//10
        w = np.linspace(0, np.pi/2, n)
        result[name] = np.r_[x[-n:]*np.cos(w)+x[:n]*np.sin(w), x[n:-n]]
    return result


def gate(signal, times, depth, attack, sustain):
    """Overlapping gates meet by maximum. Attenuation never stacks."""
    if depth < 0 or attack <= 0 or sustain <= 0:
        raise ValueError("Invalid gate parameters")
    n, hold, fall = round(attack*SR), round(sustain*SR), round(.015*SR)
    pulse = np.r_[np.arange(n)/n, np.ones(hold), 1.-np.arange(fall)/fall]
    level = np.zeros_like(signal, dtype=float)
    for t in times:
        i = round(t*SR)
        if i < 0 or i+len(pulse) > len(signal):
            raise ValueError("Gate out of bounds")
        segment = level[i:i+len(pulse)]
        np.maximum(segment, pulse, out=segment)
    floor = 10**(-depth/20)
    return signal*(floor+(1.-floor)*level)


def cases(signal, schedule, first, rate, rng):
    stamps = np.concatenate(list(schedule.values()))
    train = np.concatenate([schedule[k] for k in TRAIN])
    def clock(t):
        return first+(t-stamps[0])*rate
    centers = clock(stamps)
    for name, params in GATES.items():
        yield name, gate(signal, centers, *params)
    # Withhold all test cues, or keep them but alter training burst interiors.
    yield "training_only", gate(signal, clock(train), *GATES["quiet_edges"])
    changed = stamps.copy()
    changed[np.isin(stamps, train)] = shuffle_gaps(schedule, rng)
    yield "gap_decoy", gate(signal, clock(changed), *GATES["quiet_edges"])


def run(count):
    if count < 1:
        raise ValueError("Need at least one placement")
    schedule = read_times(SOURCE)
    start = schedule["whistle"][0]
    times = np.concatenate(list(schedule.values()))
    training = np.concatenate([schedule[k] for k in TRAIN])
    rows = [r for r in read_csv(OUT/"inventory.csv") if float(r["seconds"]) >= 35]
    curves = [onset(envelopes(load_audio(r, int(r["selected_channel"])))[0]["mid"])
              for r in rows]
    floor = scan(curves, schedule)
    print("Selected-channel comparator", rows[floor[1]]["id"], floor, flush=True)
    results = []
    for name, carrier in carriers().items():
        for nominal in (1., .5):
            for draw in range(count):
                rng = np.random.default_rng([SEED, draw])
                rate = nominal*rng.uniform(.99, 1.01)
                first = rng.uniform(2., 6.)
                centers = first+(times-start)*rate
                offset = int(rng.integers(len(carrier)))
                n = round((centers[-1]+4)*SR)
                x = carrier[(offset+np.arange(n)) % len(carrier)]
                # Anchor the gap decoy to the same draw for each reader.
                decoy = np.random.default_rng([SEED, draw, 2])
                for label, y in cases(x, schedule, first, rate, decoy):
                    curve = onset(envelopes(y)[0]["mid"])
                    z = localize(curve, schedule, floor[0], centers)
                    grid = np.rint(100*(first+(training-start)*rate)-1.5).astype(int)
                    results.append(dict(reader=name, nominal=nominal, draw=draw,
                                        rate=rate, first_s=first, case=label,
                                        known_marker_mean=float(curve[grid].mean()), **z))
            for key in (*GATES, "training_only", "gap_decoy"):
                group = [v for v in results if v["reader"] == name and
                         v["nominal"] == nominal and v["case"] == key]
                print(name, nominal, key, sum(v["localized"] for v in group),
                      sum(v["recovered"] for v in group),
                      round(float(np.mean([v["test_score"] for v in group])), 3), flush=True)
    obj = dict(seed=SEED, draws_per_reading_and_scale=count, gates=GATES,
               schedule_sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
               control_sha256=SOURCES, release_hashes={r["id"]: r["sha256"] for r in rows},
               comparator=floor, comparator_id=rows[floor[1]]["id"], records=results,
               limits="Marker-locked amplitude manipulations of two repeated recordings. "
                      "Clock scale changes marker spacing, not pitch or speech rate. "
                      "Continuous has no cues. Gap decoy retains all test cues. "
                      "Timing recovery is not a word or language test.")
    DEST.mkdir(parents=True, exist_ok=True)
    (DEST/f"continuity_{count}.json").write_text(
        json.dumps(obj, allow_nan=False)+"\n", encoding="utf8")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--placements", type=int, default=8)
    run(p.parse_args().placements)
