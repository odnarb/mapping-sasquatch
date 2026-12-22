"""Require evidence for both template halves on independent digit takes.

After vocal_digit_pairs.py, in this order at repo root:
    python -B scripts/vocal_template_coverage.py develop
    python -B scripts/vocal_template_coverage.py final

Inputs as in vocal_digit_pairs. Separate controls/fsdd_holdout uses the
same six speakers and ten digits from FSDD, test #1 and training #10.
https://github.com/Jakobovski/free-spoken-digit-dataset/tree/26eb9aaf76e81b692f806f9140c2d2777410d7a1
Free Spoken Digit Dataset contributors, CC BY-SA 4.0.
https://creativecommons.org/licenses/by-sa/4.0/

The diagnostic decomposition of #0/#9 results is post hoc. The new
two-half rule, controls and duration test were specified before scoring
the #1/#10 pairs. These new takes also appeared in a separate one-digit
study. They are not new people or a test of natural word boundaries.
"""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

import vocal_digit_pairs as pairs
from vocal_digit_pairs import bench, vp

OUT = bench.BASE / "coverage"
HOLDOUT = vp.ROOT / "controls" / "fsdd_holdout"
TEST_OFFSET = 1000000
FULL_WIDTH = 40
SHORT_WIDTH = 30
CONDITIONS = pairs.CONDITIONS["fixed"]
SHORT_CONDITIONS = pairs.CONDITIONS["native"]
RULE = "half_max_contrast"
FROZEN = "adjusted_broad_rank_contrast"


def decompose(archives):
    """Account for each step of reversal matching in the earlier probes.

    The original per-clip median rescaling divides by one positive number,
    then shifts every start by the same correction. Both can be recovered
    from the rescaled scan and the saved raw cost at the known onset.
    """
    report = {}
    positions = archives["positions"]
    rows = np.arange(len(positions))
    for cond in CONDITIONS:
        report[cond] = {}
        for feature, detector in (("rank", "rank_contrast"), ("broad_rank", FROZEN)):
            raw = archives["aligned_"+feature+"_"+cond]
            final = archives[detector+"_"+cond]
            ratio = final-np.median(final, axis=2, keepdims=True)+1
            aligned = ratio[rows, :, positions]
            if min(aligned.min(), raw.min()) <= 0:
                raise ValueError("Cannot infer raw costs from a zero reference")
            raw_best = ratio.min(-1)*(raw/aligned)
            stages = dict(raw_aligned=raw, raw_scan=raw_best,
                          ratio_aligned=aligned, ratio_scan=ratio.min(-1),
                          final_aligned=final[rows, :, positions], final_scan=final.min(-1))
            swap_offset = abs(final[:, 1].argmin(-1)-positions)
            lost = stages["final_scan"][:, 0] > stages["final_scan"][:, 1]+1e-9
            report[cond][feature] = dict(
                reversal_wins={k: int((x[:, 0]+1e-9 < x[:, 1]).sum()) for k, x in stages.items()},
                reversal_losses=int(lost.sum()),
                absolute_offset_ticks_for_losses=np.bincount(swap_offset[lost], minlength=7).tolist())
    return report


def distance(x, y):
    """Same endpoint-weighted DTW as vocal_phrase at 20% relative bandwidth."""
    if x.ndim != 3 or y.ndim != 3 or x.shape[1:] != y.shape[1:]:
        raise ValueError("Need paired feature sequences")
    width = x.shape[1]
    if width == vp.WIDTH:
        return vp.distances(x, y)
    if width not in (15, 20, 30):
        raise ValueError("Unexpected template width")
    band = width//5
    cost = ((x*x).sum(-1)[:, None, :, None]+(y*y).sum(-1)[None, :, None, :]
            -2*x[:, None] @ y.transpose(0, 2, 1)[None])
    cost = np.maximum(cost, 0).transpose(2, 3, 0, 1)
    last = np.full((width+1, len(x), len(y)), np.inf)
    last[0] = 0.
    for i in range(width):
        now = np.full_like(last, np.inf)
        for j in range(max(0, i-band), min(width, i+band+1)):
            step = cost[i, j]
            now[j+1] = step+np.minimum(last[j]+step, np.minimum(last[j+1], now[j]))
        last = now
    return last[-1]/(2*width)


def relative(costs):
    """Separate normalization over nine candidate starts in each clip."""
    return costs / np.maximum(np.median(costs, axis=2, keepdims=True), 1.e-12)


def combine(halves):
    """Require both halves for each donor before pooling the three donors."""
    if halves.ndim != 5 or halves.shape[1:] != (5, 9, 3, 2):
        raise ValueError("Need blocks by five roles, nine starts, three donors and two halves")
    result = {}
    for scale, costs in (("raw", halves), ("contrast", relative(halves))):
        result["half_mean_"+scale] = np.median(costs.mean(-1), axis=-1)
        result["half_max_"+scale] = np.median(costs.max(-1), axis=-1)
    return result


def restrict(values, name, width):
    """Keep the same nine start positions for both 600 and 800 ms."""
    if width == FULL_WIDTH:
        return values
    if width != SHORT_WIDTH:
        raise ValueError("Unexpected width")
    y = values[..., :width, :]
    if name == "spectrum":
        return y
    centered = y-y.mean(-2, keepdims=True)
    if name == "energy":
        return centered
    rms = np.sqrt((centered*centered).mean((-2,-1), keepdims=True))
    return centered/np.maximum(rms, 1.e-10)


def measure(probes, anchors, width, selection):
    """Score examples with no supplied probe location or role information."""
    def costs(name, start=0, end=width):
        x = restrict(probes[name], name, width)[:, :, start:end]
        y = restrict(anchors[name], name, width)[:, 4, start:end]
        d = distance(x.reshape(-1, end-start, x.shape[-1]), y)
        return d.reshape(-1, 5, 9, 3)

    half = width//2
    halves = np.stack([costs("broad_rank", j, j+half) for j in (0, half)], axis=-1)
    out = combine(halves)
    raw = np.median(costs("broad_rank"), axis=-1)
    contrast = relative(raw)
    shift = bench.predict(probes["nuisance"].reshape(-1, 5, 5), selection["models"][FROZEN])
    out.update(broad_raw=raw, broad_contrast=contrast, broad_adjusted=contrast-shift[:, :, None],
               spectrum=np.median(costs("spectrum"), axis=-1),
               energy=np.median(costs("energy"), axis=-1))
    return out


def collect(samples, indices, offset, conditions, slot_frames, widths, selection):
    tokens = {key: pairs.token(x, "fixed", slot_frames-2) for key, x in samples.items()}
    result = {w: {} for w in widths}
    fingerprints = []
    for i, trial in enumerate(pairs.trials()):
        y, lengths = pairs.block(tokens, trial, i, indices, offset)
        if not (lengths == 2*slot_frames*vp.FRAME).all():
            raise ValueError("Pair duration mismatch")
        fingerprints.append(hashlib.sha256(y).hexdigest())
        refs = bench.windows(bench.normalize(y[:3, bench.PREFIX:]))
        noise_seed = pairs.SEED+offset+20000+i
        x = np.concatenate([bench.scenario(y[3:], name, noise_seed) for name in conditions])
        features = bench.windows(x)
        for w in widths:
            for method, values in measure(features, refs, w, selection).items():
                result[w].setdefault(method, []).append(values)
        if (i+1) % 90 == 0:
            print(slot_frames*20, "ms slots,", i+1, "blocks processed", flush=True)
    return {w: {m: np.stack(v) for m, v in panel.items()} for w, panel in result.items()}, \
        bench.fingerprint(fingerprints)


def check_original(panel, original):
    """Verify that the first benchmark's score arrays did not drift."""
    worst = 0.
    for name, old in (("broad_adjusted", FROZEN), ("spectrum", "spectrum"), ("energy", "energy")):
        for j, cond in enumerate(CONDITIONS):
            delta = np.max(abs(panel[name][:, j]-original[old+"_"+cond]))
            worst = max(worst, float(delta))
    if not np.isfinite(worst) or worst > 1e-10:
        raise ValueError(f"Earlier scores changed, max absolute difference {worst}")
    return worst


def pool(scans):
    """Positive and negative minima from three degraded conditions only."""
    ids = [CONDITIONS.index(c) for c in bench.DEGRADED]
    return scans[:, ids].min(-1).reshape(-1, 5)


def calibrate(panel, selection):
    thresholds = {name: bench.fit_cutoff(pool(values)) for name, values in panel.items()}
    thresholds["frozen"] = selection["selection"][FROZEN]["cutoff"]
    return thresholds


def report(panel, conditions, thresholds):
    positions = np.array([r[3] for r in pairs.trials()])
    scores = {}
    for method, threshold in thresholds.items():
        values = panel["broad_adjusted" if method == "frozen" else method]
        entry = dict(cutoff=threshold, conditions={})
        for j, name in enumerate(conditions):
            entry["conditions"][name] = pairs.describe(values[:, j], threshold, positions)
        if conditions == CONDITIONS:
            minima = pool(values)
            entry["degraded"] = bench.summary(minima, threshold)
            entry["speakers"] = {k: bench.summary(v, threshold) for k, v in
                                 zip(pairs.SPEAKERS, np.split(minima, len(pairs.SPEAKERS)))}
        scores[method] = entry
    return scores


def digest():
    return bench.fingerprint([bench.code_digest(), Path(__file__).read_text(encoding="utf8"),
                              Path(pairs.__file__).read_text(encoding="utf8")])


def save(folder, name, result):
    target = folder/(name+".json")
    content = json.dumps(result, indent=2, allow_nan=False)+"\n"
    if target.exists() and target.read_text(encoding="utf8") != content:
        raise ValueError("Refusing to overwrite a different existing result")
    target.write_text(content, encoding="utf8")


def run(stage):
    selection = bench.load_lock(bench.BASE/"develop"/"selection.json", bench.code_digest())
    if selection["selection_sha256"] != pairs.LOCK:
        raise ValueError("Expected the original synthetic benchmark lock")
    output = OUT/stage
    output.mkdir(parents=True, exist_ok=True)
    earlier, fingerprint = pairs.load_samples(pairs.SOURCE)
    if fingerprint != pairs.PCM_LOCK:
        raise ValueError("Earlier FSDD samples changed")
    details = dict(stage=stage, source_sha256=digest(), primary=RULE,
                   synthetic_lock=pairs.LOCK, development_pcm=fingerprint,
                   roles=bench.ROLES, voices=pairs.SPEAKERS,
                   limitations="Digit clips are reused within and across artificial pairs. "
                               "Only utterance takes and constructed contexts change across subsets. "
                               "There are still six speakers and no natural phrase transitions. "
                               "Do not count repeated blocks or conditions as independent.")
    if stage == "develop":
        panels, rendered = collect(earlier, (0, 9), 0, CONDITIONS, 20, (FULL_WIDTH,), selection)
        full = panels[FULL_WIDTH]
        with np.load(pairs.OUT/"fixed.npz", allow_pickle=False) as old:
            details["score_check"] = check_original(full, old)
            details["post_hoc"] = decompose(old)
        lock = dict(source_sha256=digest(), thresholds=calibrate(full, selection),
                    rendered_sha256=rendered, development_pcm=fingerprint, primary=RULE)
        lock["lock_sha256"] = bench.fingerprint(lock)
        save(output, "lock", lock)
    elif stage == "final":
        lock = json.loads((OUT/"develop"/"lock.json").read_text(encoding="utf8"))
        expected = lock.pop("lock_sha256")
        if (expected != bench.fingerprint(lock) or lock["source_sha256"] != digest()
                or lock["development_pcm"] != fingerprint or lock["primary"] != RULE):
            raise ValueError("Development lock drift")
        lock["lock_sha256"] = expected
        samples, test_pcm = pairs.load_samples(HOLDOUT, (1, 10))
        seen = {hashlib.sha256(x).hexdigest() for x in earlier.values()}
        if any(hashlib.sha256(x).hexdigest() in seen for x in samples.values()):
            raise ValueError("PCM reused between development and test")
        details.update(holdout_pcm=test_pcm, seed_offset=TEST_OFFSET)
        panels, rendered = collect(samples, (1, 10), TEST_OFFSET, CONDITIONS, 20,
                                   (FULL_WIDTH,), selection)
        full = panels[FULL_WIDTH]
        short, compressed = collect(samples, (1, 10), TEST_OFFSET, SHORT_CONDITIONS, 15,
                                    (FULL_WIDTH, SHORT_WIDTH), selection)
        details["short_sha256"] = compressed
        for width, panel in short.items():
            key = "short_"+str(width*20)
            details[key] = report(panel, SHORT_CONDITIONS, lock["thresholds"])
            np.savez_compressed(output/(key+".npz"), **panel)
    else:
        raise ValueError("Unknown stage")
    details.update(lock_sha256=lock["lock_sha256"], rendered_sha256=rendered,
                   full=report(full, CONDITIONS, lock["thresholds"]))
    save(output, "report", details)
    np.savez_compressed(output/"full.npz", **full)
    return details


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("develop", "final"))
    report_data = run(parser.parse_args().stage)
    print("Lock", report_data["lock_sha256"])
    for method, scores in report_data["full"].items():
        pooled = scores["degraded"]
        print(method, "balanced", round(pooled["balanced"], 4), "hits", pooled["hits"],
              "false", pooled["false"], "top", pooled["top"], "swap wins", pooled["wins"][0])
