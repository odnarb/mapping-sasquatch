"""Challenge a frozen motion detector using a different delay interpolator.

From repo root, run the local calibration in vocal_drift_audit.py and the
local transfer in vocal_echo_transfer.py first. Then run:
python -B scripts/vocal_drift_transfer.py --local --phase freeze
python -B scripts/vocal_drift_transfer.py --local --phase all --workers 3

No parameters are fitted. All methods use the same examples. Compare signed
linear movement rendered with linear and 24-tap Lanczos interpolation. Also
test curvature, out-of-grid movement and added noise. Distinct seeds from
development and prior simulations. No audio is saved. Speech windows are
reused from the original transfer for a descriptive paired comparison.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import time

if __name__ == "__main__":
    for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[name] = "1"

import numpy as np

import vocal_drift_audit as vd

vt, va, dp = vd.vt, vd.va, vd.dp
TIME = vd.GRID/(vd.N-1)
SEEDS = range(94100, 94612)
BATCH = 4
RADIUS = 12
CONDITIONS = ("dry", "linear", "lanczos", "curved", "outside", "colored9db")
METRICS = ("any_raw", "raw", *(f"{k}/{m}" for k in vd.METHODS for m in vd.FIELDS))


def kernel(lag, drift, bend=0.):
    """Lanczos-12 interpolation over 24 taps, with zero extension."""
    trajectory = vd.GRID-lag-drift*TIME-bend*np.sin(np.pi*TIME)
    tap = np.floor(trajectory).astype(int)[:, None]+np.arange(1-RADIUS, RADIUS+1)
    dist = trajectory[:, None]-tap
    weights = np.sinc(dist)*np.sinc(dist/RADIUS)
    weights /= weights.sum(axis=1, keepdims=True)
    weights[(tap < 0) | (tap >= vd.N)] = 0.
    weights[(trajectory < 0) | (trajectory > vd.N-1)] = 0.
    return np.clip(tap, 0, vd.N-1), weights


def delay(y, params):
    idx, weights = params
    return np.einsum("ij,ij->i", y[idx], weights)


def cases(seed, shapes):
    """Compare both source counts with the very same movement and noise."""
    rng = np.random.default_rng([seed, 1196])
    signals = {name: (y, ref) for name, y, ref, _ in va.cases(seed, shapes)
               if name in ("single", "dual", "single_colored_9db")}
    single = signals["single"][0]
    noise = signals["single_colored_9db"][0]-va.unit(single)
    lag = rng.uniform(.12*vd.SR, .43*vd.SR)
    gain = rng.uniform(.45, .95)
    sign = rng.choice([-1, 1])
    drift = rng.uniform(8, 48)*sign
    outside = rng.uniform(72, 112)*sign
    bend = rng.uniform(12, 24)*rng.choice([-1, 1])
    actual = (lag, drift, 0.)
    for group in ("single", "dual"):
        y, truth = signals[group]
        yield group+"/dry", y, truth, None
        yield group+"/linear", va.reflect(y, lag, gain, drift=drift), truth, actual
    for name, motion in (("lanczos", actual), ("curved", (lag, drift, bend)),
                         ("outside", (lag, outside, 0.))):
        params = kernel(*motion)
        for group in ("single", "dual"):
            y, truth = signals[group]
            z = y+gain*delay(y, params)
            yield group+"/"+name, z, truth, motion
            if name == "lanczos":
                yield group+"/colored9db", va.unit(z)+noise, truth, motion


def compare(rows):
    """Measure within-seed costs for the same underlying sources."""
    tables = {k: np.asarray(t) for k, t in rows.items()}
    details = vd.summarize(rows)
    for name, arr in tables.items():
        info = details[name]
        for method in vd.METHODS:
            for action in ("veto", "rescue"):
                left = info["raw"]-info[method][action]
                info[method][action+"_removed"] = left
                info[method][action+"_removed_ci"] = va.wilson(left, len(arr))
        group, cond = name.split("/")
        if cond == "dry":
            continue
        base = "linear" if cond == "lanczos" else "lanczos"
        ref = tables[group+"/"+base]
        if arr.shape != ref.shape:
            raise ValueError("Unpaired results")
        if cond != "linear":
            info["minus_"+base] = {m: vd.paired(ref[:, j], arr[:, j])
                                    for j, m in enumerate(METRICS)}
        info["raw_minus_dry"] = vd.paired(tables[group+"/dry"][:, 1], arr[:, 1])
    return details


def frozen():
    profiles = va.profiles(True)
    hashes = {key: hashlib.sha256(value.tobytes()).hexdigest() for key, value in profiles.items()}
    scripts = {p.name: vt.digest(p) for p in map(Path, (vd.__file__, vt.__file__,
                                                       va.__file__, dp.__file__))}
    options = []
    for file in (va.DEST/"motion/local").glob("*/development.json"):
        r = json.loads(file.read_text(encoding="utf8"))
        m = r["meta"]
        if (m["scripts"] == scripts and m["noise"] == hashes and m["numpy"] == np.__version__
                and m["dev"] == [vd.DEV.start, vd.DEV.stop-1] and m["rates"] == list(vd.RATES)):
            options.append((file, r["rules"]))
    if len(options) != 1:
        raise ValueError("Require one compatible local motion calibration")
    source, rules = options[0]
    transfer = va.DEST/"transfer.json"
    meta = dict(seeds=[SEEDS.start, SEEDS.stop-1], count=len(SEEDS), conditions=list(CONDITIONS),
                scripts={**scripts, Path(__file__).name: vt.digest(Path(__file__))},
                calibration=vt.digest(source), rules=rules, noise=hashes, numpy=np.__version__,
                human_inputs=vt.digest(transfer), taps=2*RADIUS, rates=list(vd.RATES),
                plan="Signed movement 8 to 48 samples. Outside 72 to 112. Curved 12 to 24 "
                     "sample sine bend. Same sources, gains and delays. Midpoint within 1 ms "
                     "primary, full 17-point path secondary. Count raw, veto and rescued pitch "
                     "alarms for single sources, correct detections for dual sources.")
    tag = hashlib.sha256(json.dumps(meta).encode()).hexdigest()[:16]
    return va.DEST/"kernel"/tag, meta, list(profiles.values())


def voices(rules):
    baseline = json.loads((va.DEST/"transfer.json").read_text(encoding="utf8"))
    records = {"linear": [], "lanczos": []}
    for key, group, _, y, meta, spans in vt.sources():
        if group != "human":
            continue
        clip = baseline["clips"][key]
        if clip["provenance"] != meta:
            raise ValueError("Changed control file")
        for start, block, reason in vt.windows(y, spans):
            if reason:
                continue
            condition = clip["blocks"][str(start)]["drift"]
            lag, drift = condition["expected"], condition["drift"]
            actual = (lag, drift, 0.)
            for name, z in (("linear", va.reflect(block, lag, vt.GAIN, drift=drift)),
                            ("lanczos", block+vt.GAIN*delay(block, kernel(*actual)))):
                records[name].append(vd.score(z, None, actual, rules))
    first, second = (np.asarray(records[k]) for k in ("linear", "lanczos"))
    if len(first) != baseline["groups"]["human"]["windows"] or not len(first):
        raise ValueError("Incomplete human controls")
    return dict(counts=vd.summarize(records, False),
                gained={m: int((second[:, i] > first[:, i]).sum()) for i, m in enumerate(METRICS)},
                lost={m: int((second[:, i] < first[:, i]).sum()) for i, m in enumerate(METRICS)},
                scope="Repeated dependent speech windows. Same positive drifts as earlier transfer.")


def worker(job):
    start, shapes, rules = job
    output = {}
    for seed in range(start, min(SEEDS.stop, start+BATCH)):
        for key, y, truth, actual in cases(seed, shapes):
            output.setdefault(key, []).append(vd.score(y, truth, actual, rules))
    return start, output


def run(workers, phase):
    if not 1 <= workers <= 4:
        raise ValueError("Use 1 to 4 workers")
    folder, meta, shapes = frozen()
    print(folder, flush=True)
    plan = folder/"frozen.json"
    if plan.exists() and json.loads(plan.read_text(encoding="utf8")) != meta:
        raise ValueError("Changed protocol")
    if phase == "freeze":
        folder.mkdir(parents=True, exist_ok=True)
        if not plan.exists():
            va.save(plan, meta)
        print("Frozen", len(SEEDS), "seeds per condition", flush=True)
        return
    if not plan.is_file():
        raise ValueError("Freeze this protocol first")
    rules = meta["rules"]
    if phase in ("controls", "all"):
        start = time.perf_counter()
        control = voices(rules)
        va.save(folder/"controls.json", dict(meta=meta, **control,
                                            elapsed_s=round(time.perf_counter()-start, 3)))
        print("Speech controls", control["counts"], flush=True)
        if phase == "controls":
            return

    begin = time.perf_counter()
    starts = range(SEEDS.start, SEEDS.stop, BATCH)

    def path(s):
        return folder/f"{s}-{min(SEEDS.stop, s+BATCH)-1}.json"

    jobs = [(s, shapes, rules) for s in starts if not path(s).exists()]
    if jobs:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            for i, (s, row) in enumerate(pool.map(worker, jobs), 1):
                va.save(path(s), row)
                if i == 1 or i % 8 == 0 or i == len(jobs):
                    print("Chunks", i, "/", len(jobs), round(time.perf_counter()-begin, 2), flush=True)
    records = {}
    for s in starts:
        for name, row in json.loads(path(s).read_text(encoding="utf8")).items():
            records.setdefault(name, []).extend(row)
    expected = {group+"/"+c for group in ("single", "dual") for c in CONDITIONS}
    if set(records) != expected or any(len(v) != len(SEEDS) for v in records.values()):
        raise ValueError("Incomplete challenge")
    results = compare(records)
    va.save(folder/"summary.json", dict(meta=meta, results=results, jobs=len(jobs),
                                         elapsed_s=round(time.perf_counter()-begin, 3)))
    for label, row in results.items():
        print(label, row["raw"], row["motion"]["rescue"], "of", row["n"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", action="store_true", required=True)
    parser.add_argument("--phase", choices=("freeze", "synthetic", "controls", "all"), required=True)
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    run(args.workers, args.phase)
