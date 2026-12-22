"""Natural and constructed controls for vocal_block_orientation.py.

Old Massett Haida openings and printed absence proxies from the frozen
vocal_phrase_transfer reader manifest. Same-reader only. Source, credits and
license in that module. Animal controls are deduplicated by original source.
FSDD uses distinct index 9 and 0 recordings and the fixed-duration processing
in vocal_digit_pairs. Two-token clips are constructed, never natural phrases.
Swapped pairs reuse each utterance once in a different order.

Run python -B scripts/vocal_orientation_controls.py or add --synthetic.
No field or listener files. Reused panels are not independent observations.
"""
import argparse
import json

import numpy as np

import vocal_block_orientation as block
import vocal_transfer_power as power
from vocal_field_order import features
from vocal_phrase import FRAME, WIDTH
from vocal_scan import OUT, decode

DEST = OUT/"orientation_controls.json"
SIM = OUT/"orientation_synthetic.json"
LENGTH = FRAME*WIDTH
SEED = 1683592
DRAWS = 512


def residual(clips):
    return block.phase.normalize(features(np.stack(clips))["residual"])


def panel(q, a):
    pairs = block.distances(q, a)
    events = block.evaluate([pairs], np.arange(len(q)), len(q)+np.arange(len(a)))
    anchors = block.evaluate([pairs], np.zeros(len(q), int), 1+np.arange(len(a)), anchors_only=True)
    return dict(shape=[len(q), len(a)], events=events, anchors=anchors)


def peak_window(y):
    """One original 800 ms context around the strongest eligible 20 ms frame."""
    if len(y) < LENGTH:
        raise ValueError("Incomplete negative clip")
    frame_power = np.mean(y[:len(y)//FRAME*FRAME].reshape(-1, FRAME).astype(float)**2, axis=1)
    middle = FRAME//2 + FRAME*np.arange(len(frame_power))
    starts = middle-LENGTH//2
    eligible = (starts >= 0) & (starts+LENGTH <= len(y))
    if not eligible.any():
        return y[:LENGTH]
    pos = starts[np.where(eligible, frame_power, -np.inf).argmax()]
    return y[pos:pos+LENGTH]


def reader_panels():
    import vocal_phrase_transfer as source

    clips = {k: [] for k in ("anchor", "opening", "printed_absence")}
    for row, path in source.reader_files():
        role = row["cohort"]
        if role in clips:
            x, _, _ = source.extent(decode(path), True)
            clips[role].append(x[:LENGTH])
    q, a, absent = (residual(clips[k]) for k in clips)
    if (len(q), len(a), len(absent)) != (3, 5, 30):
        raise ValueError("Reader control set changed")
    animals = {}
    for row, path in source.animal_files():
        key = row["source"]
        if key not in animals:
            animals[key] = peak_window(decode(path))
    return dict(openings=panel(q, a),
                printed_absence=[panel(q, group) for group in np.split(absent, 6)],
                animal_sources=len(animals), animals=panel(q, residual(list(animals.values()))))


def digit_panels():
    import vocal_digit_pairs as source

    samples, fingerprint = source.load_samples(source.SOURCE)
    tokens = {key: source.token(value, "fixed") for key, value in samples.items()}

    def pairs(index, speaker, swapped):
        order = ((1, 0) if swapped else (0, 1))
        return residual([np.concatenate([tokens[index, speaker, j+i] for i in order])
                         for j in range(0, 10, 2)])

    queries = [pairs(9, speaker, False) for speaker in source.SPEAKERS]
    result = dict(fingerprint=fingerprint)
    for swapped in (False, True):
        anchors = [pairs(0, speaker, swapped) for speaker in source.SPEAKERS]
        q, a = np.vstack(queries), np.vstack(anchors)
        groups = np.repeat(np.arange(len(anchors)), 5)
        pooled = panel(q, a)
        pooled["speaker"] = block.evaluate([block.distances(q, a)], groups, groups)
        result["swapped" if swapped else "same"] = dict(
            pooled=pooled, within=[panel(x, y) for x, y in zip(queries, anchors)])
    return result


def recorded():
    obj = dict(reader=reader_panels(), digits=digit_panels(), metrics=list(power.METRICS),
               interpretation="Same-reader proxies and matched constructed clips. Descriptive only.")
    DEST.write_text(json.dumps(obj, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    print("Reader, animal and digit controls complete")


def simulation_cases():
    return [i for i, c in enumerate(power.cases())
            if i == 0 or (c["fraction"] == .20 and c["copies"] in (1, 3))]


def simulate(shape, index):
    """Reuse the same paired corpus, both orientations and every candidate."""
    nq, na = shape
    q, _, bank, use = power.scene(shape, index)
    selected = use[simulation_cases()]
    keep, ids = np.unique(selected, return_inverse=True)
    pairs = block.distances(q, bank[keep])
    records = []
    for mode in ("events", "anchors"):
        qi, ai = block.group_ids([None]*nq, [None]*na, mode)
        signs, _ = block.assignments(int(ai.max())+1, [SEED, *shape, index], DRAWS,
                                     anchors_only=mode == "anchors")
        cases = []
        for which in ids.reshape(selected.shape):
            s = block.contrasts(pairs[:, :, which], signs, qi, ai)
            cases.append((s <= s[:1]+block.TOL).sum(0))
        records.append(cases)
    return records


def synthetic():
    trials = []
    for i in range(power.TRIALS):
        trials.append([simulate(shape, i) for shape in power.SHAPES])
        if (i+1) % 25 == 0:
            print(i+1, flush=True)
    ranks = np.asarray(trials)
    obj = dict(seed=SEED, input_seed=power.SEED, cases=[power.cases()[k] for k in simulation_cases()],
               trials=power.TRIALS, metrics=list(power.METRICS), shapes=power.SHAPES, draws=DRAWS,
               axes=["trial", "shape", "clock", "case", "metric"], clocks=["events", "anchors"],
               top_rank=DRAWS//20, hits=(ranks <= DRAWS//20).sum(0).tolist(), ranks=ranks.tolist())
    SIM.write_text(json.dumps(obj, allow_nan=False)+"\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--synthetic", action="store_true")
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True, parents=True)
    if args.synthetic:
        synthetic()
    else:
        recorded()
