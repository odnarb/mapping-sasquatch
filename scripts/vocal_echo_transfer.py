"""Transfer the frozen synthetic delay rule to local control recordings.

Run from repository root after vocal_scan, vocal_overlap and vocal_selfcheck:
python -B scripts/vocal_echo_transfer.py --local
Optional local controls follow vocal_dual_pitch. Known hax page copies are
excluded. Animal excerpts can have common sources and do not verify species.
No audio is saved. All transformations are confined to in-memory speech
controls. Echo injection starts at each window's left edge, as in the
synthetic audit. Original acoustics and speaker counts remain unknown.
"""
import argparse
from collections import defaultdict
import hashlib
import os
from pathlib import Path
import time

if __name__ == "__main__":
    for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[name] = "1"

import numpy as np

import vocal_echo_audit as va

dp = va.dp
# Selected once by vocal_echo_audit on local development seeds 51000..51127.
RULE = dict(method="compressed", index=1, threshold=.04642287270810814)
SEED = 182043
SPEECH = ("human", "synth_speech", "human_mix")
EXCLUDED = ("hax_10", "hax_11")
FLOOR_DB = -75
GAIN = .70


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sources():
    """Yield (key, group, detail, signal, provenance, replay spans)."""
    spans = dp.masks(dp.OUT)
    for row in dp.rows(dp.OUT/"inventory.csv"):
        if row["role"] not in ("target", "field", "comparison"):
            continue
        key, path = row["id"], dp.ROOT/row["path"]
        path.resolve().relative_to(dp.ROOT.resolve())
        if digest(path) != row["sha256"]:
            raise ValueError("Stale inventory for "+key)
        channel = int(row["selected_channel"])
        meta = dict(sha256=row["sha256"], channel=channel)
        yield key, row["role"], key, dp.decode(path, channel), meta, spans[key]+spans[path]

    extra = [(p.parent.name+"_"+p.stem, p) for p in
             sorted((dp.ROOT/"controls/haida_negatives/hdn").glob("*/*.mp3"))]
    pairs = {}
    for key, path in [*dp.external(), *extra]:
        if key in EXCLUDED:
            continue
        group = "synth_speech" if key.startswith("rate") else "human"
        detail = key.split("_")[0].split("-")[0]
        if path.parent.parent.name == "hdn":
            detail = "hdn_extra"
        elif path.parent.name == "mzv":
            detail = "mzv"
        y = dp.decode(path)
        if key.startswith(("hdn_", "hax_")):
            pairs[key] = y
        yield key, group, detail, y, dict(sha256=digest(path), channel=0), []

    # Equalize full recording variance, then sum only the common duration.
    # No guarantee of simultaneous voicing or distinct speakers per window.
    for i in range(2, 17):
        keys = [f"{k}_{i:02}" for k in ("hdn", "hax")]
        if all(k in pairs for k in keys):
            a, b = (pairs[k] for k in keys)
            n = min(len(a), len(b))
            mix = a[:n]/a.std()+b[:n]/b.std()
            yield f"mix_{i:02}", "human_mix", "sum", mix/np.max(abs(mix)), dict(inputs=keys), []

    animals = dp.ROOT/"controls/animals"
    for folder in (animals, animals/"canids"):
        manifest = folder/"provenance.csv"
        if not manifest.exists():
            continue
        for row in dp.rows(manifest):
            path = animals/row["relative_path"]
            path.resolve().relative_to(animals.resolve())
            if digest(path) != row["sha256"]:
                raise ValueError("Stale animal inventory")
            meta = dict(sha256=row["sha256"], channel=0, source_id=row["source_id"])
            yield "animal_"+path.stem, "animal", row["category"], dp.decode(path), meta, []


def windows(y, spans):
    """Disjoint windows fixed at zero. Keep a reason for each excluded window."""
    for start in range(0, len(y)-va.N+1, va.N):
        block = y[start:start+va.N].astype(float)
        end = start+va.N
        if not np.isfinite(block).all():
            raise ValueError("Nonfinite input")
        if any(a < end/va.SR and b > start/va.SR for a, b in spans):
            reason = "replay"
        elif np.std(block) < 10**(FLOOR_DB/20):
            reason = "quiet"
        else:
            reason = None
        yield start, block, reason


def variants(key, group, start, y):
    """One lag and drift per underlying block, independent of input order."""
    yield "original", y, None, 0.
    if group not in SPEECH:
        return
    tag = hashlib.sha256(f"{SEED}|{key}|{start}".encode()).digest()
    rng = np.random.default_rng(int.from_bytes(tag[:8], "little"))
    lag = int(rng.integers(round(.12*va.SR), round(.43*va.SR)))
    drift = rng.uniform(8, 48)
    yield "static", va.reflect(y, lag, GAIN), lag, 0.
    yield "weak", va.reflect(y, lag, .25), lag, 0.
    yield "filtered", va.reflect(y, lag, GAIN, smooth=True), lag, 0.
    yield "drift", va.reflect(y, lag, GAIN, drift=drift), lag, drift


def evaluate(y, expected, drift):
    """Return window-wise flags and the location of the strongest delay."""
    lag, value = va.lags(y)[RULE["index"]]
    flagged = abs(value) >= RULE["threshold"]
    # Drift may move more than 1 ms. Report both the original fixed-lag
    # criterion and the more generous entire injected interval +/- 1 ms.
    start_hit = range_hit = None
    if expected is not None:
        tol = .001*va.SR
        start_hit = flagged and abs(lag-expected) <= tol
        range_hit = flagged and expected-tol <= lag <= expected+drift+tol
    events = dp.screen(y/abs(y).max())["events"]
    rescue = bool(events)
    if flagged and events:
        cleaned = va.inverse(y, lag)
        other = dp.screen(cleaned/abs(cleaned).max())["events"]
        rescue = any(va.survives(event, other) for event in events)
    return dict(lag=lag, strength=value, alarm=flagged, expected=expected, drift=drift,
                at_start=start_hit, in_range=range_hit, raw=bool(events),
                veto=bool(events) and not flagged, rescue=rescue)


def inspect(key, group, detail, y, meta, spans):
    blocks = {}
    excluded = dict(replay=0, quiet=0)
    for start, block, reason in windows(y, spans):
        if reason is not None:
            excluded[reason] += 1
            continue
        blocks[start] = {name: evaluate(z, lag, drift)
                         for name, z, lag, drift in variants(key, group, start, block)}
    return dict(group=group, detail=detail, provenance=meta, samples=len(y), excluded=excluded,
                tail=len(y) % va.N, blocks=blocks)


def summarize(clips, by_detail=False):
    """Descriptive paired counts only. Windows and files can share sources."""
    grouped = defaultdict(list)
    for clip in clips.values():
        group = clip["group"] + ("/"+clip["detail"] if by_detail else "")
        grouped[group].append(clip)
    result = {}
    for group, files in grouped.items():
        blocks = [b for x in files for b in x["blocks"].values()]
        rows = {}
        for name in blocks[0] if blocks else ():
            treated = [b[name] for b in blocks]
            row = {k: sum(r[k] for r in treated) for k in ("alarm", "raw", "veto", "rescue")}
            row["clips_with_alarm"] = sum(any(b[name]["alarm"] for b in f["blocks"].values())
                                           for f in files)
            if name != "original":
                for k in ("at_start", "in_range"):
                    row[k] = sum(r[k] for r in treated)
                row["new_alarm"] = sum(b[name]["alarm"] and not b["original"]["alarm"] for b in blocks)
                row["new_raw"] = sum(b[name]["raw"] and not b["original"]["raw"] for b in blocks)
                row["lost_raw"] = sum(b["original"]["raw"] and not b[name]["raw"] for b in blocks)
            rows[name] = row
        result[group] = dict(clips=len(files), usable=sum(bool(f["blocks"]) for f in files),
                             windows=len(blocks), variants=rows,
                             excluded={k: sum(f["excluded"][k] for f in files)
                                       for k in ("replay", "quiet")})
    return result


def run():
    before = time.perf_counter()
    if va.METHODS[RULE["index"]] != RULE["method"]:
        raise ValueError("Changed lag method order")
    clips = {}
    for source in sources():
        key = source[0]
        if key in clips:
            raise ValueError("Duplicate control "+key)
        clips[key] = inspect(*source)
        if len(clips) % 20 == 0:
            print("Inspected", len(clips), "files or mixes", flush=True)
    report = dict(seed=SEED, rule=RULE, gain=GAIN, weak_gain=.25, excluded=EXCLUDED,
                  window=va.N, sr=va.SR, floor_db=FLOOR_DB, numpy=np.__version__,
                  scripts={p.name: digest(p) for p in map(Path, (__file__, va.__file__, dp.__file__))},
                  scope="Descriptive only. Repeated files or windows are dependent. Lag and pitch "
                        "alarms on originals have no verified label. Drift range extends from the "
                        "starting delay to its final value, plus or minus 1 ms.",
                  groups=summarize(clips), breakdown=summarize(clips, True), clips=clips,
                  execution_s=round(time.perf_counter()-before, 3))
    va.DEST.mkdir(parents=True, exist_ok=True)
    va.save(va.DEST/"transfer.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", action="store_true", required=True)
    parser.parse_args()
    result = run()
    for group, rec in result["groups"].items():
        print(group, rec["windows"], "windows", rec["variants"])
    print("Elapsed seconds", result["execution_s"])
