"""Independent simulation benchmarks for absolute DTW and direction contrast.

Run python -B scripts/vocal_direction_transfer.py first. The separate --field
pass requires the frozen calibration and a qualifying held-out contrast. No
listener input. CPU reference distances only. Synthetic exchangeability does
not extend to real recordings. Field ranks describe model mismatch as well as
possible signal and are never probabilities of a source or a language.

All anchors are reversed in time, without looking at the planted indices.
Smaller costs and smaller original-minus-reversed differences favor the
original orientation. Every orientation repeats the entire matching rule.
"""
import argparse
import hashlib
import json
from time import perf_counter

import numpy as np

import vocal_transfer_power as power
import vocal_phase_null as phase

DEST = phase.OUT/"direction_calibration.json"
FIELD = phase.OUT/"direction_field.json"
METHODS = ("absolute", "direction")
CALIBRATION = 999
FIRST = 1_000_000  # Disjoint from the 200 held-out panels, including both shapes.
TOP = 50
STRICT = 3  # floor(.05 * 1000 / (2 shapes * 2 methods * 4 metrics))


def scores(q, bank, use):
    """[case, method, metric] and the unplanted all-pair median per orientation."""
    costs, pooled = [], []
    for anchors in (bank, bank[:, ::-1]):
        d = phase.reference(q, anchors)
        selected = d[:, use].transpose(1, 0, 2)
        costs.append(power.statistics(selected))
        pooled.append(float(np.median(selected[0])))
    original, reversed_ = costs
    return np.stack([original, original-reversed_], axis=1), pooled


def rank(calibration, x):
    """Count ties against the test observation, including itself in the rank."""
    return 1 + (calibration[:, None] <= x[None]+1e-10).sum(axis=0)


def calibrate(shape):
    values, drift = [], []
    for i in range(FIRST, FIRST+CALIBRATION):
        q, _, bank, use = power.scene(shape, i)
        score, pooled = scores(q, bank[:shape[1]], use[:1])
        values.append(score[0])
        drift.append(pooled)
        if (i-FIRST+1) % 250 == 0:
            print(shape, "calibrated", len(values), flush=True)
    return np.stack(values), np.asarray(drift)


def validation(shape, calibration):
    ranks = []
    for i in range(power.TRIALS):
        q, _, bank, use = power.scene(shape, i)
        values, _ = scores(q, bank, use)
        ranks.append(rank(calibration, values))
        if (i+1) % 50 == 0:
            print(shape, "held out", len(ranks), flush=True)
    return np.stack(ranks)


def summary(ranks, cutoff):
    """Wilson intervals are conditional on this frozen calibration panel."""
    hits = ranks <= cutoff
    out = []
    for i, name in enumerate(METHODS):
        for j, metric in enumerate(power.METRICS):
            y = hits[:, :, i, j]
            independent = power.rate(y[:, 0])
            grid = y[:, 1:].reshape(len(y), len(power.FRACTIONS), 2, len(power.COPIES))
            counts = []
            for k, count in enumerate(power.COPIES):
                first, curve = None, []
                for f, frac in enumerate(power.FRACTIONS):
                    forward, reverse = grid[:, f, :, k].T
                    row = dict(fraction=frac, forward=power.rate(forward), reverse=power.rate(reverse),
                               paired=power.paired(forward, reverse))
                    if (first is None and row["forward"]["rate"] >= .80 and
                            row["reverse"]["rate"] <= .10 and independent["rate"] <= .10):
                        first = frac
                    curve.append(row)
                counts.append(dict(copies=count, first_qualified=first, curve=curve))
            out.append(dict(method=name, metric=metric, independent=independent, counts=counts))
    return out


def design():
    return dict(version=1, seed=power.SEED, nuisance=list(map(list, power.PARAMS)),
                calibration=CALIBRATION, first=FIRST, held_out=power.TRIALS,
                shapes=list(map(list, power.SHAPES)), methods=list(METHODS),
                metrics=list(power.METRICS), cases=power.cases(), top=TOP, strict=STRICT,
                rank_axes=["trial", "case", "method", "metric"])


def simulation():
    start = perf_counter()
    output = []
    for shape in power.SHAPES:
        calibration, drift = calibrate(shape)
        ranks = validation(shape, calibration)
        output.append(dict(shape=list(shape), calibration=calibration.tolist(),
                           pooled_medians=drift.tolist(), ranks=ranks.tolist(),
                           primary=summary(ranks, TOP), stringent=summary(ranks, STRICT)))
    obj = dict(design=design(), results=output, elapsed_s=perf_counter()-start)
    path = DEST.with_suffix(".tmp")
    path.write_text(json.dumps(obj, allow_nan=False)+"\n", encoding="utf-8")
    path.replace(DEST)
    print("Completed in", round(obj["elapsed_s"], 2), "seconds")


def qualified(results):
    """Permit all frozen field comparisons if any primary contrast qualifies."""
    return any(c["first_qualified"] is not None for r in results for row in r["primary"]
               if row["method"] == "direction" for c in row["counts"])


def benchmark(q, a, frozen):
    """Apply every method and report both orientation-wide diagnostic medians."""
    if [len(q), len(a)] != frozen["shape"]:
        raise ValueError("Field shape differs from the preselected benchmark")
    calibration = np.asarray(frozen["calibration"])
    drift = np.asarray(frozen["pooled_medians"])
    if calibration.shape != (CALIBRATION, len(METHODS), len(power.METRICS)) or drift.shape != (CALIBRATION, 2):
        raise ValueError("Incomplete simulation benchmark")
    values, pooled = scores(q, a, np.arange(len(a))[None])
    index = rank(calibration, values)[0]
    measures = []
    for i, method in enumerate(METHODS):
        for j, metric in enumerate(power.METRICS):
            measures.append(dict(method=method, metric=metric, value=float(values[0, i, j]),
                                 rank=int(index[i, j]), null_median=float(np.median(calibration[:, i, j]))))
    return dict(measures=measures, reversed_costs=(values[0, 0]-values[0, 1]).tolist(),
                pooled_original_reversed=pooled,
                pooled_benchmark=np.quantile(drift, [.025, .5, .975], axis=0).tolist())


def field():
    data = DEST.read_bytes()
    frozen = json.loads(data)
    if frozen["design"] != design() or not qualified(frozen["results"]):
        raise ValueError("Missing qualifying direction benchmark or design changed")
    index, digest = phase.source()
    rows = []
    for alt, audio, fields in phase.channels(index):
        plans = [("within", [phase.A], [phase.B]), ("across", [phase.A, phase.B], fields)]
        for (name, left, right), ref in zip(plans, frozen["results"]):
            _, x = phase.locations(audio, index["tracks"], left, "strict", True)
            _, y = phase.locations(audio, index["tracks"], right, "strict", True)
            q, a = phase.normalize(x["residual"]), phase.normalize(y["residual"])
            result = benchmark(q, a, ref)
            rows.append(dict(comparison=name, alternate=alt, shape=ref["shape"], **result))
            print(name, alt, [m["rank"] for m in result["measures"]])
    obj = dict(index_sha256=digest, calibration_sha256=hashlib.sha256(data).hexdigest(),
               interpretation="Descriptive synthetic benchmark only. No field exchangeability assumed.",
               results=rows)
    FIELD.write_text(json.dumps(obj, allow_nan=False, indent=2)+"\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--field", action="store_true", help="Apply the frozen benchmark where eligible")
    args = parser.parse_args()
    phase.OUT.mkdir(exist_ok=True, parents=True)
    if args.field:
        field()
    else:
        simulation()
