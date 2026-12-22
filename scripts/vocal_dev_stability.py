"""Replay open-set development calibration under different white-noise draws.

Run after vocal_open_set.py --lock with OPENBLAS_NUM_THREADS=1 and
python -B scripts/vocal_dev_stability.py. No held-out takes are read.
The same fifty negative searches per fold are measured repeatedly, so
these draws measure sensitivity to added noise only. The original locked
cutoffs remain unchanged. No threshold is selected from these results.
"""
import hashlib
import json

import numpy as np

import vocal_open_set as bench

DEST = bench.OUT/"development_stability.json"
DRAWS = 24
CONDITION = "white12"
METHODS = ("unit", "spectrum")


def negative_scores(costs):
    """Unaggregated inputs for both candidate and nine-class thresholds."""
    folds = []
    for held in range(6):
        values = [bench.negatives(bench.fold(costs, i, held))
                  for i in range(6) if i != held]
        folds.append(np.concatenate(values))
    x = np.stack(folds)
    return dict(search=x.min(2), candidate=x.reshape(len(folds), -1))


def sensitivity(scores, locked):
    """Apply each development draw's cutoffs to every other development draw."""
    if (scores.ndim != 3 or scores.shape[0] < 2 or scores.shape[1:] not in
            ((6, 50), (6, 450)) or not np.isfinite(scores).all()):
        raise ValueError("Expected [draws, 6 speakers, 50 or 450 negatives]")
    cuts = np.array([[bench.cutoff(z) for z in block] for block in scores])
    if not np.array_equal(cuts[0], locked):
        raise ValueError("Could not reproduce original development thresholds")
    # [cutoff draw, probe-noise draw, held speaker]
    rates = np.mean(scores[None, :, :, :] < cuts[:, None, :, None], axis=-1)
    macro = rates.mean(2)
    fresh = rates[0, 1:]
    m = fresh.mean(1)
    return dict(locked_initial=float(macro[0,0]), frozen_fresh=float(m.mean()),
                frozen_fresh_by_fold=fresh.mean(0).tolist(), frozen_fresh_by_draw=m.tolist(),
                frozen_above_five=int(np.sum(m > .05+1e-12)),
                cutoffs=cuts.tolist(), transfer_macro=macro.tolist())


def run():
    saved = bench.LOCK.read_bytes()
    lock = json.loads(saved)
    if lock["version"] != bench.version():
        raise ValueError("Development script version changed")
    voices, hashes, (x, a) = bench.data(bench.BASE, 0, 9)
    if voices != lock["voices"] or hashes != lock["hashes"]:
        raise ValueError("Development set changed")
    raw, unit = bench.preparation(a)
    scores = {k: [] for k in METHODS}
    for draw in range(DRAWS):
        m = bench.matrix(x, a, raw, unit, CONDITION, False, draw)
        for k in METHODS:
            scores[k].append(negative_scores(m[k]))
    report = {}
    for k in METHODS:
        report[k] = {}
        for rule in ("candidate", "search"):
            values = np.stack([z[rule] for z in scores[k]])
            frozen = [v[rule] for v in lock["thresholds"][CONDITION][k]]
            result = sensitivity(values, frozen)
            report[k][rule] = result
            m = result["frozen_fresh_by_draw"]
            print(k, rule, result["locked_initial"], result["frozen_fresh"], min(m), max(m))
    obj = dict(lock_sha256=hashlib.sha256(saved).hexdigest(),
               provenance_sha256=bench.digest(bench.BASE/"provenance.csv"),
               condition=CONDITION, draws_including_lock=DRAWS, speakers=voices,
               results=report,
               limits="Development utterances reused. Fold and noise sensitivities "
                      "are dependent. No held-out or population error estimates.")
    DEST.write_text(json.dumps(obj, indent=2, allow_nan=False)+"\n", encoding="utf8")


if __name__ == "__main__":
    run()
