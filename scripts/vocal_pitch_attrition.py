"""Why did known two-file mixtures fail the sustained pitch screen?

Run after vocal_natural_motion:
python -B scripts/vocal_pitch_attrition.py --local --workers 3

Exploratory, before any echo veto. Keep all spectral, separation, continuity,
motion and pitch-agreement rules. Compare minimum duration and frame origin
on every uncombined source and mixture, without changing production code.
Origins overlap and cannot serve as independent repeats. Pitch estimates
from unmixed sources are proxies. An order reversal can be a pitch error.
"""
import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import json
import os
from pathlib import Path
import time

if __name__ == "__main__":
    for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[name] = "1"

import numpy as np

import vocal_natural_motion as nm

dp, va, vt, vk = nm.dp, nm.va, nm.vt, nm.vk
ORIGINS = (0, 5, 10, 15)
MINIMA = (8, 6, 4)
STAGES = ("any", "enough", "consecutive", "smooth", "moving", "raw", "supported")


def split_runs(mask, pitch):
    """Adjacent valid estimates are split again at a >90 cent pitch jump."""
    idx = np.flatnonzero(mask)
    if not len(idx):
        return [], []
    delta = np.diff(idx) > 1
    change = abs(np.diff(1200*np.log2(pitch[idx]), axis=0)).max(axis=1) > dp.MAX_STEP
    contiguous = np.split(idx, np.flatnonzero(delta)+1)
    smooth = np.split(idx, np.flatnonzero(delta | change)+1)
    return contiguous, smooth


def stages(track, agree, minimum):
    """Furthest stage reached by any candidate within the supplied mask."""
    pitch = track[:, :2]
    marked = pitch[:, 0] > 0
    contiguous, smooth = split_runs(marked, pitch)
    reached = [bool(marked.any()), bool(marked.sum() >= minimum),
               any(len(ids) >= minimum for ids in contiguous), False, False, False, False]
    for ids in smooth:
        if len(ids) < minimum:
            continue
        reached[3] = True
        cents = 1200*np.log2(pitch[ids])
        if np.ptp(cents, axis=0).min() < dp.MIN_SPAN:
            continue
        reached[4] = True
        if np.ptp(cents[:, 1]-cents[:, 0]) < dp.MIN_RATIO:
            continue
        reached[5] = True
        if agree is not None and agree[ids].sum() >= .8*len(ids):
            reached[6] = True
    return dict(zip(STAGES, reached))


def crossings(a, b, eligible):
    """Require separated endpoints and uninterrupted *source-specific* pitch.

    Count an order reversal anywhere, and a stricter crossing within 300 ms.
    Between strict endpoints both sources must remain voiced and balanced
    with no pitch jump larger than 90 cents per 20 ms hop. Crossing frames
    that fall below the 1.12 frequency ratio are ineligible by construction.
    """
    balanced = (a[:, 2] > 0) & (b[:, 2] > 0) & (abs(a[:, 0]-b[:, 0]) <= 12)
    tracks = np.column_stack((a[:, 2], b[:, 2]))
    order = np.sign(tracks[:, 0]-tracks[:, 1])
    reverse = bool((order[eligible] > 0).any() and (order[eligible] < 0).any())
    cross = False
    for span in split_runs(balanced, tracks)[1]:
        idx = span[eligible[span]]
        if len(idx) > 1 and np.any((np.diff(idx) <= 15) & (np.diff(order[idx]) != 0)):
            cross = True
    near = balanced & ~eligible
    return dict(balanced=int(balanced.sum()), near=int(near.sum()), reversal=reverse, crossing=cross,
                balanced_run=bool(nm.longest(balanced) >= 8))


def reference(a, b):
    left, right = nm.dry(a), nm.dry(b)
    active, eligible, ref = nm.geometry(left, right)
    opportunities = np.zeros(len(eligible), dtype=bool)
    for event in nm.moving(ref, eligible):
        start = round(event["start_s"]*nm.SR/dp.HOP)
        opportunities[start:start+event["frames"]] = True
    counts = dict(total_frames=len(eligible), coactive=int(active.sum()), eligible=int(eligible.sum()),
                  eligible_run=bool(nm.longest(eligible) >= 8), moving_run=bool(opportunities.any()),
                  moving_frames=int(opportunities.sum()), **crossings(left, right, eligible))
    return ref, eligible, opportunities, counts


def analyze(z, target):
    track = dp.estimate(z)
    valid = track[:, 0] > 0
    result = dict(marked=int(valid.sum()))
    agree = None
    if target is not None:
        ref, eligible, opportunities, _ = target
        delta = abs(1200*np.log2(np.maximum(1., track[:, :2])/np.maximum(1., ref)))
        agree = eligible & (delta <= 50).all(axis=1)
        result.update(marked_eligible=int((valid & eligible).sum()), agreeing=int(agree.sum()),
                      marked_moving=int((valid & opportunities).sum()),
                      agreeing_moving=int((agree & opportunities).sum()))
        # This mask is diagnostic only. Production flags are always computed
        # on the unmasked mixture and compared with the prior report below.
        restricted = np.where(opportunities[:, None], track, 0.)
        result["within_reference"] = stages(restricted, agree, 8)
    result["passes"] = {str(n): stages(track, agree, n) for n in MINIMA}
    return result


def trial(job):
    r, a, b = job
    if b is not None:
        b = nm.shift(b, r["shift"])
    y = a if b is None else a+b
    z = y+vt.GAIN*vk.delay(y, vk.kernel(r["lag"], r["drift"]))
    waves = {"dry": y/abs(y).max(), "echo": z/abs(z).max()}
    report = {k: r[k] for k in ("kind", "group", "a", "b", "shift", "contrast")}
    origins = []
    for ms in ORIGINS:
        offset = round(ms*nm.SR/1000)
        target = None if b is None else reference(a[offset:], b[offset:])
        item = {key: analyze(signal[offset:], target) for key, signal in waves.items()}
        if target is not None:
            item["reference"] = target[3]
        origins.append(item)
    # Require exact agreement at the original origin before any comparisons.
    for key in waves:
        base = origins[0][key]
        if (base["passes"]["8"]["raw"] != r[key]["raw"] or base["marked"] != r[key]["paired_frames"]
                or base["passes"]["8"]["supported"] != r[key].get("supported", False)
                or base.get("agreeing", 0) != r[key].get("agree_frames", 0)):
            raise ValueError("Failed to reproduce original pitch screen")
    if b is not None:
        baseline = origins[0]["reference"]
        if baseline["moving_run"] != r["moving_run"] or baseline["eligible"] != r["eligible_frames"]:
            raise ValueError("Failed to reproduce dry opportunity")
    return dict(**report, origins=origins)


def totals(items):
    return {k: sum(d[k] for d in items) for k in items[0] if not isinstance(items[0][k], dict)}


def summarize(rows):
    """Keep frame, mixture and distinct-source denominators separate."""
    mixed = rows[0]["kind"] != "single"
    block = [r["origins"][0] for r in rows]
    out = dict(n=len(rows), distinct_anchors=len({r["a"] for r in rows}))
    if mixed:
        out["reference"] = totals([b["reference"] for b in block])
        groups = {}
        for tag in ("reversal", "crossing"):
            for value in (False, True):
                sub = [b for b in block if b["reference"][tag] == value]
                if sub:
                    groups[tag+"_"+str(int(value))] = dict(
                        n=len(sub), reference=totals([b["reference"] for b in sub]),
                        dry=totals([b["dry"] for b in sub]),
                        raw=sum(b["dry"]["passes"]["8"]["raw"] for b in sub))
        out["order"] = groups
    for mode in ("dry", "echo"):
        result = dict(frames=totals([b[mode] for b in block]),
                      attrition=totals([b[mode]["passes"]["8"] for b in block]))
        if mixed:
            result["within_reference"] = totals([b[mode]["within_reference"] for b in block])
        for n in MINIMA:
            test = {}
            for key in ("raw", "supported") if mixed else ("raw",):
                hits = np.array([[v[mode]["passes"][str(n)][key] for v in r["origins"]] for r in rows])
                count = hits.sum(axis=1)
                test[key] = dict(original=int(hits[:, 0].sum()), any=int((count > 0).sum()),
                                 multiple=int((count >= 2).sum()), all=int((count == len(ORIGINS)).sum()))
            result[str(n)] = test
        out[mode] = result
    return out


def run(workers):
    if not 1 <= workers <= 4:
        raise ValueError("Use 1 to 4 workers")
    begin = time.perf_counter()
    path = va.DEST/"natural_motion.json"
    prior = json.loads(path.read_text(encoding="utf8"))
    for name, digest in prior["scripts"].items():
        if vt.digest(Path(__file__).with_name(name)) != digest:
            raise ValueError("Changed source script")
    waves, meta = nm.inputs()
    if prior["sources"] != meta:
        raise ValueError("Changed recordings")
    jobs = ((r, waves[r["a"]], waves.get(r["b"])) for r in prior["rows"])
    rows = []
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for i, record in enumerate(pool.map(trial, jobs, chunksize=4), 1):
            rows.append(record)
            if i % 100 == 0:
                print(i, "blocks", round(time.perf_counter()-begin, 2), flush=True)
    groups = defaultdict(list)
    for row in rows:
        key = row["kind"]
        groups[key].append(row)
        groups[key+"/"+row["group"]].append(row)
        if row["contrast"]:
            groups[key+"/"+row["group"]+"/"+row["contrast"]].append(row)
    result = dict(origins_ms=ORIGINS, minimum_frames=MINIMA,
                  source_sha256=vt.digest(path), script_sha256=vt.digest(Path(__file__)),
                  groups={k: summarize(g) for k, g in groups.items()}, rows=rows,
                  elapsed_s=round(time.perf_counter()-begin, 3),
                  scope="Exploratory sensitivity grid. Stage counts and reference geometry "
                        "use original alignment only. Raw pitch screening precedes echo veto. "
                        "Multiple origins share samples. Dry estimates are proxies. "
                        "Mixtures and enriched selections reuse source material.")
    va.save(va.DEST/"pitch_attrition.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--local", action="store_true", required=True)
    result = run(parser.parse_args().workers)
    for key in ("single", "paired", "enriched"):
        print(key, result["groups"][key]["dry"]["attrition"])
    print("Elapsed seconds", result["elapsed_s"])
