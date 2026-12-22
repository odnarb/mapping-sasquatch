"""Check transfer of the frozen delay and pitch screens to natural sources.

From repository root, after vocal_echo_transfer with local FSDD controls:
python -B scripts/vocal_natural_motion.py --local --workers 3

All observations are dependent and descriptive. Taking two source files
guarantees a mix, not two distinct moving pitches or even simultaneous voicing.
Only the FSDD files are designated isolated speakers. Animal labels indicate
recording provenance only. No listening materials or audio files are written.

FSDD contributors, CC BY-SA 4.0, source and license in private manifests.
https://github.com/Jakobovski/free-spoken-digit-dataset
"""
import argparse
from collections import defaultdict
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

import vocal_drift_transfer as vk

vd, vt, va, dp = vk.vd, vk.vt, vk.va, vk.dp
N, SR = vd.N, vd.SR
# Selected on simulated development clips only by vocal_drift_audit.
CUT = .1128143170963577
SEED = 402611
SHIFTS = sorted(range(-15, 16), key=abs)
LEVEL = -30  # dB relative to that source's highest dry frame
F = 1+(N-dp.WINDOW)//dp.HOP


def center(y):
    """Center whole isolated tokens in silence, without changing time scale."""
    if not 0 < len(y) <= N:
        raise ValueError("Isolated digit longer than the analysis window")
    start = (N-len(y))//2
    z = np.zeros(N)
    z[start:start+len(y)] = y-y.mean()
    return va.unit(z)


def shift(y, hops):
    """Shift the second source without wrapping around the block boundary."""
    k = hops*dp.HOP
    if abs(k) >= len(y):
        raise ValueError("Shift beyond clip")
    if not k:
        return y
    out = np.zeros_like(y)
    if k > 0:
        out[k:] = y[:-k]
    else:
        out[:k] = y[-k:]
    return out


def dry(y):
    """Autocorrelation and activity criteria independent of the mix screen."""
    frames = np.lib.stride_tricks.sliding_window_view(y, dp.WINDOW)[::dp.HOP]
    db, _, pitch, coherence, _ = dp.metrics(frames).T
    active = db >= db.max()+LEVEL
    voiced = active & (coherence >= .80) & (pitch >= dp.LOW) & (pitch <= dp.HIGH)
    return np.column_stack((db, active, np.where(voiced, pitch, 0)))


def geometry(a, b):
    """Broadcast across possible pairings, always using the unmixed inputs."""
    lo = np.minimum(a[..., 2], b[..., 2])
    hi = np.maximum(a[..., 2], b[..., 2])
    active = (a[..., 1] > 0) & (b[..., 1] > 0)
    eligible = active & (lo > 0) & (hi >= 1.12*lo) & (abs(a[..., 0]-b[..., 0]) <= 12)
    return active, eligible, np.stack((lo, hi), axis=-1)


def longest(mask):
    indices = np.arange(1, mask.shape[-1]+1)
    last_fail = np.maximum.accumulate(np.where(mask, 0, indices), axis=-1)
    return (indices-last_fail).max(axis=-1)


def moving(ref, eligible):
    return dp.runs(np.column_stack((ref*eligible[:, None], eligible)))


def choose(a, options):
    """Enrich overlap using only dry features. No mixed spectral estimates.

    Prefer a dry moving run, then longest contiguous eligibility, total
    eligible frames and total active frames. Search at most +/-300 ms.
    Edges use silence. Actual eligibility is recomputed after the shift.
    """
    if not options:
        raise ValueError("Empty pairing pool")
    x = np.stack(list(options.values()))
    index = np.arange(F)-np.asarray(SHIFTS)[:, None]
    pool = x[:, np.clip(index, 0, F-1)].copy()
    pool[:, (index < 0) | (index >= F)] = [-120., 0., 0.]
    pool = pool.reshape(-1, F, 3)
    active, eligible, ref = geometry(a, pool)
    length = longest(eligible)
    ranking = np.lexsort((np.arange(len(length)), -active.sum(1), -eligible.sum(1), -length))
    winner = ranking[0]
    for i in ranking:
        if length[i] < dp.MIN_FRAMES:
            break
        if moving(ref[i], eligible[i]):
            winner = i
            break
    person, offset = divmod(int(winner), len(SHIFTS))
    return list(options)[person], SHIFTS[offset]


def inputs():
    """Get only unmodified individual sources, never field recordings or mixes."""
    waves, meta = {}, {}
    for folder, allowed in (("fsdd", {0, 9}), ("fsdd_holdout", {1, 10})):
        root = dp.ROOT/"controls"/folder
        for r in dp.rows(root/"provenance.csv"):
            path = root/r["relative_path"]
            path.resolve().relative_to(root.resolve())
            take, digit, speaker = int(r["index"]), int(r["digit"]), r["speaker"]
            if (take not in allowed or digit not in range(10) or vt.digest(path) != r["sha256"]
                    or r["split"] != ("train" if take >= 9 else "test")):
                raise ValueError("Invalid FSDD control")
            key = f"{speaker}/{take}/{digit}"
            if key in waves:
                raise ValueError("Duplicate FSDD key")
            waves[key] = center(dp.decode(path).astype(float))
            cohort = "fsdd_rank" if take == 9 else "fsdd_eval"
            meta[key] = dict(group=cohort, source=speaker, file=key, digit=digit, take=take,
                             sha256=r["sha256"])
    if len(waves) != 240 or len({m["sha256"] for m in meta.values()}) != 240:
        raise ValueError("Need both sets of 120 unique FSDD files")
    prior = json.loads((va.DEST/"transfer.json").read_text(encoding="utf8"))
    for key, group, detail, y, provenance, spans in vt.sources():
        if group not in ("human", "animal"):
            continue
        rec = prior["clips"][key]
        if rec["provenance"] != provenance:
            raise ValueError("Changed reference collection")
        for start, block, reason in vt.windows(y, spans):
            if reason:
                continue
            label = f"{key}/{start}"
            if label in waves or str(start) not in rec["blocks"]:
                raise ValueError("Changed or duplicated window")
            source = provenance.get("source_id", key if detail == "reading" else detail)
            cohort = "animal" if group == "animal" else "reading" if detail == "reading" else "haida"
            waves[label] = va.unit(block-block.mean())
            meta[label] = dict(group=cohort, source=source, file=key, detail=detail, start=start,
                               sha256=provenance["sha256"])
    return waves, meta


def rank_speakers(meta, refs):
    """One median per digit with qualifying frames, then per speaker. Take 9 only."""
    values = defaultdict(list)
    for k, row in meta.items():
        if row["group"] != "fsdd_rank":
            continue
        f0 = refs[k][:, 2]
        if (f0 > 0).any():
            values[row["source"]].append(float(np.median(f0[f0 > 0])))
    if len(values) != 6 or min(map(len, values.values())) < 5:
        raise ValueError("Insufficient FSDD rank evidence")
    return {k: float(np.median(v)) for k, v in sorted(values.items(), key=lambda x: np.median(x[1]))}


def design(meta, refs):
    """Matched disjoint window pairs followed by separate dry-enriched pairs."""
    ranks = rank_speakers(meta, refs)
    speakers = list(ranks)
    pairs, enriched = [], []

    def add(group, a, b, pool, contrast=None):
        pairs.append((group, a, b, 0, contrast))
        other, hops = choose(refs[a], {k: refs[k] for k in pool})
        enriched.append((group, a, other, hops, contrast))

    for j, (lo, hi) in enumerate(zip(speakers[:3], reversed(speakers[3:])), 1):
        for take in (0, 1, 10, 9):
            for digit in range(10):
                a, b = f"{lo}/{take}/{digit}", f"{hi}/{take}/{digit}"
                group = meta[a]["group"]
                pool = [k for k, r in meta.items() if r["group"] == group and r["source"] == hi]
                add(group, a, b, pool, f"{j}-{7-j}")
    hdn = [k for k in meta if k.startswith("hdn_")]
    for a in [k for k in meta if k.startswith("hax_")]:
        b = "hdn_"+a[4:]
        if b in meta:
            add("haida", a, b, hdn)
    greek = [k for k in meta if k.startswith("reading_greek/")]
    for a in [k for k in meta if k.startswith("reading_latin/")]:
        b = "reading_greek/"+a.split("/")[-1]
        if b in meta:
            add("reading", a, b, greek)
    for left, right in (("dog", "frog"), ("crow", "sheep"), ("cow", "pig"), ("wolf", "coyote")):
        x, y = [[k for k, r in meta.items() if r.get("detail") == label] for label in (left, right)]
        for a, b in zip(x, y):
            add("animal", a, b, [k for k in y if meta[a]["source"] != meta[k]["source"]])
    used = [k for _, a, b, _, _ in pairs for k in (a, b)]
    if len(used) != len(set(used)):
        raise ValueError("Matched pairs must be disjoint")
    for _, a, b, _, _ in pairs+enriched:
        if meta[a]["source"] == meta[b]["source"]:
            raise ValueError("Pair shares source ID")
    return ranks, pairs, enriched


def movement(anchor):
    tag = hashlib.sha256(f"{SEED}/{anchor}".encode()).digest()
    rng = np.random.default_rng(int.from_bytes(tag[:8], "little"))
    return (float(rng.uniform(.12*SR, .43*SR)), float(rng.uniform(8, 48)*rng.choice([-1, 1])), 0.)


def measure(y, ref, eligible, expected):
    """Same 29-rate search and survival check for controls and mixtures."""
    _, peak = vd.search(y)
    alarm = abs(peak.score) >= CUT
    track = dp.estimate(y/abs(y).max())
    events = dp.runs(track)
    raw = bool(events)
    retained = events
    if alarm and events:
        z = vd.cancel(y, peak)
        residual = dp.screen(z/abs(z).max())["events"]
        retained = [e for e in events if va.survives(e, residual)]
    record = dict(alarm=alarm, raw=raw, veto=raw and not alarm, rescue=bool(retained),
                  paired_frames=int((track[:, 0] > 0).sum()))
    if expected:
        hits = vd.localize(peak, expected)
        record.update(midpoint=alarm and hits[1], path17=alarm and hits[2])
    if ref is not None:
        error = abs(1200*np.log2(np.maximum(1., track[:, :2])/np.maximum(1., ref)))
        agree = eligible & (error <= 50).all(axis=1)
        record["agree_frames"] = int(agree.sum())

        def supported(rows):
            for e in rows:
                i = round(e["start_s"]*SR/dp.HOP)
                if agree[i:i+e["frames"]].sum() >= .8*e["frames"]:
                    return True
            return False

        record["supported"] = supported(events)
        record["supported_rescue"] = supported(retained)
    return record


def trial(job):
    kind, group, anchor, partner, hops, contrast, a, b, params = job
    record = dict(kind=kind, group=group, a=anchor, b=partner, shift=hops,
                  contrast=contrast, lag=params[0], drift=params[1])
    ref = eligible = None
    y = a
    if b is not None:
        b = shift(b, hops)
        active, eligible, ref = geometry(dry(a), dry(b))
        y = a+b
        record.update(active_run=bool(longest(active) >= dp.MIN_FRAMES),
                      eligible_frames=int(eligible.sum()),
                      eligible_run=bool(longest(eligible) >= dp.MIN_FRAMES),
                      moving_run=bool(moving(ref, eligible)))
    record["dry"] = measure(y, ref, eligible, None)
    echo = y+vt.GAIN*vk.delay(y, vk.kernel(*params))
    record["echo"] = measure(echo, ref, eligible, params)
    return record


def summarize(rows, meta):
    """Track missed raw positives separately from losses after screening."""
    def count(sub, key):
        return sum(bool(r.get(key)) for r in sub)

    result = dict(n=len(rows), anchors=len({r["a"] for r in rows}),
                  partners=len({r["b"] for r in rows if r["b"] is not None}))
    mixed = rows[0]["kind"] != "single"
    if mixed:
        result.update({k: count(rows, k) for k in ("active_run", "eligible_run", "moving_run")})
        result["eligible_frames"] = sum(r["eligible_frames"] for r in rows)
    for name in ("dry", "echo"):
        subset = [r[name] for r in rows]
        stats = {k: sum(r[k] for r in subset) for k in subset[0]}
        stats["raw_lost_to_rescue"] = stats["raw"]-stats["rescue"]
        if mixed:
            stats["missed_when_moving"] = sum(r["moving_run"] and not r[name]["raw"] for r in rows)
            stats["supported_when_moving"] = sum(r["moving_run"] and r[name]["supported"] for r in rows)
        else:
            for unit in ("file", "source"):
                stats[unit+"s"] = len({meta[r["a"]][unit] for r in rows})
                for flag in ("raw", "rescue", "alarm"):
                    stats[unit+"s_"+flag] = len({meta[r["a"]][unit] for r in rows if r[name][flag]})
        result[name] = stats
    for marker in ("raw", "rescue", "supported") if mixed else ("raw", "rescue"):
        result["lost_after_injection_"+marker] = sum(r["dry"][marker] and not r["echo"][marker]
                                                      for r in rows)
        result["new_after_injection_"+marker] = sum(r["echo"][marker] and not r["dry"][marker]
                                                     for r in rows)
    return result


def run(workers):
    if not 1 <= workers <= 4:
        raise ValueError("Use 1 through 4 workers")
    begin = time.perf_counter()
    waves, meta = inputs()
    refs = {k: dry(y) for k, y in waves.items()}
    ranks, pairs, enriched = design(meta, refs)
    print("Singles, matched and enriched", len(waves), len(pairs), len(enriched), flush=True)
    control = {b: a for _, a, b, _, _ in pairs}
    # Original singles and their matched sum get identical delay paths.
    def jobs():
        for k, y in waves.items():
            yield ("single", meta[k]["group"], k, None, 0, None, y, None, movement(control.get(k, k)))
        for kind, array in (("paired", pairs), ("enriched", enriched)):
            for g, a, b, hops, contrast in array:
                yield kind, g, a, b, hops, contrast, waves[a], waves[b], movement(a)

    rows = []
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for i, record in enumerate(pool.map(trial, jobs(), chunksize=4), 1):
            rows.append(record)
            if i % 80 == 0:
                print(i, "blocks", round(time.perf_counter()-begin, 2), "s", flush=True)
    grouped = defaultdict(list)
    for r in rows:
        key = r["kind"]+"/"+r["group"]
        grouped[key].append(r)
        if r["contrast"]:
            grouped[key+"/"+r["contrast"]].append(r)
    result = dict(seed=SEED, threshold=CUT, gain=vt.GAIN, n=N, sr=SR, relative_db=LEVEL,
                  ranks_hz=ranks, numpy=np.__version__, sources=meta,
                  scripts={p.name: vt.digest(p) for p in map(Path, (__file__, vk.__file__, vd.__file__,
                                                                 vt.__file__, va.__file__, dp.__file__))},
                  scope="Matched windows are disjoint within the primary pairs. Enriched pairs "
                        "use dry autocorrelation, may reuse partners, and have no independent "
                        "validation status. Source groups may contain unlabelled background "
                        "sounds. Agreement with dry pitches is a proxy, not a verified label. "
                        "FSDD take 9 determines ranks. Other takes are separate by utterance.",
                  groups={k: summarize(v, meta) for k, v in grouped.items()}, rows=rows,
                  elapsed_s=round(time.perf_counter()-begin, 3))
    va.DEST.mkdir(parents=True, exist_ok=True)
    va.save(va.DEST/"natural_motion.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", action="store_true", required=True)
    parser.add_argument("--workers", type=int, default=2)
    report = run(parser.parse_args().workers)
    for group, row in report["groups"].items():
        if group.count("/") == 1:
            print(group, row["n"], row["dry"]["raw"], row["echo"]["raw"], row["echo"]["rescue"])
    print("Elapsed seconds", report["elapsed_s"])
