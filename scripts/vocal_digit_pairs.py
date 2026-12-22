"""Transfer the pre-Mark synthetic phrase detector to paired real digit clips.

Run at repo root after scripts/vocal_phrase_bench.py develop --render:
    python -B scripts/vocal_digit_pairs.py
Requires local controls/fsdd/{provenance.csv,recordings/} with indices 0,9.
Free Spoken Digit Dataset contributors, CC BY-SA 4.0
https://github.com/Jakobovski/free-spoken-digit-dataset/tree/26eb9aaf76e81b692f806f9140c2d2777410d7a1
https://creativecommons.org/licenses/by-sa/4.0/

These are constructed sequences, without natural transitions. We reuse
60 distinct test tokens in 540 matched blocks. No model or threshold is
refitted and repeated blocks are not independent evidence. All recordings
and results stay private. No external services or playback.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import wave

import numpy as np

import vocal_phrase_bench as bench
from vocal_phrase_bench import vp

SOURCE = vp.ROOT / "controls" / "fsdd"
OUT = bench.BASE / "digit_pairs"
SPEAKERS = ("george", "jackson", "lucas", "nicolas", "theo", "yweweler")
REVISION = "26eb9aaf76e81b692f806f9140c2d2777410d7a1"
LOCK = "adee6f6f1295774a1bec0ebe328f41c8e85c3ac1f91561ddcbeb5111c5d912fa"
PCM_LOCK = "42e0fe622513e3ce72e65a5525cdd6ba67ced0454e2f344085bcccfdac40b927"
SEED = 392628
HZ = 8000
SLOT = round(.4*vp.SR)
GAP = round(.02*vp.SR)
METHODS = ("rank_contrast", "adjusted_broad_rank_contrast", *bench.BASELINES,
           *bench.ORDERLESS.values(), "nuisance_only")
CONDITIONS = {"fixed": ("clean", *bench.DEGRADED, bench.STRESS),
              "native": ("clean", "room_pink6")}
# For each nonzero separation d, add these offsets (mod 10) to the first
# digit to get two distinct substitutions. Every one of the five roles
# then spans all 90 unequal pairs exactly once for each held-out speaker.
OFFSETS = ((2,3), (1,4), (1,5), (1,6), (1,7), (1,8), (9,1), (1,9), (3,2))


def trials():
    for s, speaker in enumerate(SPEAKERS):
        donors = tuple(SPEAKERS[(s+j) % len(SPEAKERS)] for j in (1, 2, 3))
        for a in range(10):
            for d, (u, v) in enumerate(OFFSETS, start=1):
                b, c, e = (a+d) % 10, (a+u) % 10, (a+v) % 10
                pairs = ((a,b), (b,a), (c,b), (a,e), (c,e))
                yield speaker, donors, pairs, 3+(a+d+s) % 4


def load_samples(root, indices=(0, 9)):
    with (root/"provenance.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = {r["relative_path"]: r for r in csv.DictReader(f)}
    samples, hashes = {}, []
    for index in indices:
        for speaker in SPEAKERS:
            for digit in range(10):
                name = f"recordings/{digit}_{speaker}_{index}.wav"
                p = root/name
                row = rows[name]
                if (hashlib.sha256(p.read_bytes()).hexdigest() != row["sha256"]
                        or f"/{REVISION}/{name}" not in row["source_url"]
                        or (int(row["index"]), row["speaker"], int(row["digit"])) != (index, speaker, digit)
                        or row["split"] != ("test" if index < 5 else "train")
                        or row["license"] != "CC BY-SA 4.0"):
                    raise ValueError(f"Unexpected source or hash for {name}")
                with wave.open(str(p)) as audio:
                    if (audio.getframerate(), audio.getnchannels(), audio.getsampwidth()) != (HZ,1,2):
                        raise ValueError(f"Need 8 kHz mono PCM16 for {name}")
                    raw = audio.readframes(audio.getnframes())
                digest = hashlib.sha256(raw).hexdigest()
                if digest != row["pcm_sha256"] or digest in hashes:
                    raise ValueError(f"Unexpected or duplicate PCM for {name}")
                hashes.append(digest)
                samples[index, speaker, digit] = np.frombuffer(raw, "<i2")/32768.
    return samples, bench.fingerprint(hashes)


def active(x):
    """Leave 10 ms guard frames around sustained energy for duration matching."""
    stride = HZ//100
    power = (x[:len(x)//stride*stride].reshape(-1, stride)**2).mean(1)
    high = power > np.maximum(power.max()*10**(-35/10), 1e-12)
    runs = np.flatnonzero(high[1:] & high[:-1])
    if not len(runs):
        raise ValueError("No sustained token activity")
    return x[max(runs[0]-1, 0)*stride:(runs[-1]+3)*stride]


def stretch(x, frames=18):
    """WSOLA to a specified number of 20 ms frames, default 360 ms at 8 kHz.

    40 ms frames, 20 ms hop, +/-8 ms lag search. This can introduce
    distortions or omit sounds, hence the separate unwarped comparison.
    """
    hop = HZ//50
    if not isinstance(frames, int) or frames < 3:
        raise ValueError("Need a whole number of frames with two-frame overlap")
    n = frames*hop
    if x.ndim != 1 or len(x) < 2*hop or not np.isfinite(x).all():
        raise ValueError("Expected a finite mono token of at least 40 ms")
    out = np.zeros(n)
    out[:2*hop] = x[:2*hop]
    fade = .5-.5*np.cos(np.linspace(0, np.pi, hop))
    for i in range(1, frames-1):
        pos = i*hop
        source = round((len(x)-2*hop)*i/(frames-2))
        if i < frames-2:
            lo = max(0, source-64)
            hi = min(len(x)-2*hop, source+64)
            window = x[lo:hi+hop]
            patch = out[pos:pos+hop]
            norm = np.sqrt(np.convolve(window**2, np.ones(hop), "valid") * (patch@patch))
            agreement = np.correlate(window, patch, "valid")/np.maximum(norm, 1.e-15)
            source = lo+np.argmax(agreement-1.e-5*np.abs(np.arange(lo, hi+1)-source))
        out[pos:pos+hop] = out[pos:pos+hop]*(1-fade)+x[source:source+hop]*fade
        out[pos+hop:pos+2*hop] = x[source+hop:source+2*hop]
    return out


def token(x, mode, frames=18):
    """Upsample, taper and normalize each digit. Pad 20 ms on both sides."""
    if mode not in CONDITIONS:
        raise ValueError("Unknown timing condition")
    raw = stretch(active(x), frames) if mode == "fixed" else x
    y = np.zeros(2*len(raw))
    y[::2] = raw
    kernel = np.sinc(np.arange(-64, 65)/2)*np.kaiser(129, 8.)
    y = np.convolve(y, 2*kernel/kernel.sum(), "same")
    fade = np.hanning(round(vp.SR*.01))
    y[:len(fade)//2] *= fade[:len(fade)//2]
    y[-len(fade)//2:] *= fade[len(fade)//2:]
    return np.pad(bench.normalize(y), GAP)


def context(excluded, seed):
    digits = sorted(set(range(10))-set(excluded))
    rng = np.random.default_rng(seed)
    return tuple(rng.permutation(digits)), tuple(rng.permutation(digits))


def assemble(tokens, key, pair, carrier, position):
    """Equal 1.6 s scans, 400 ms pre-roll. Record aperture clipping separately."""
    def concatenate(digits):
        return np.concatenate([tokens[(*key, int(d))] for d in digits])
    before, after = map(concatenate, carrier)
    foreground = concatenate(pair)
    origin = position*vp.FRAME*vp.STEP+bench.PREFIX
    width = bench.LENGTH+bench.PREFIX
    left = np.tile(before, origin//len(before)+1)[-origin:]
    right = np.tile(after, width//len(after)+1)
    return np.concatenate((left, foreground, right))[:width], len(foreground)


def block(tokens, trial, index, indices=(0, 9), seed_offset=0):
    speaker, donors, pairs, position = trial
    varied = {d for pair in pairs for d in pair}
    context_test = context(varied, SEED+seed_offset+index)
    probe = [assemble(tokens, (indices[0],speaker), pair, context_test, position) for pair in pairs]
    anchors = []
    for donor in donors:
        seed = SEED+seed_offset+10000+100*SPEAKERS.index(donor)+10*pairs[0][0]+pairs[0][1]
        anchors.append(assemble(tokens, (indices[1],donor), pairs[0], context(pairs[0], seed), 4))
    signals, spans = zip(*(anchors+probe))
    return np.stack(signals), np.array(spans)


def aligned_costs(features, anchors, position):
    """Diagnostic before scan contrast and nuisance correction.

    Time order can leak through the nine-start denominator, even for a
    frame-set comparison. Use the known assembly position only here.
    """
    costs = {}
    for name in ("rank", "broad_rank"):
        a = anchors[name][:, 4]
        q = features[name][:, position]
        for prefix, fn in (("", vp.distances), ("bag_", bench.unordered_distances)):
            costs[prefix+name] = np.median(fn(q, a), axis=1).reshape(-1, 5)
    return costs


def compare_block(y, names, index, selection, position):
    anchor = y[:3, bench.PREFIX:]
    clean = bench.normalize(anchor)
    k = 4*vp.STEP*vp.FRAME
    corr = max(bench.max_corr(a[k:k+vp.WIDTH*vp.FRAME], p[bench.PREFIX:])
               for a in clean for p in y[3:])
    probes = np.concatenate([bench.scenario(y[3:], c, SEED+20000+index) for c in names])
    reps = bench.windows(probes)
    anchors = bench.windows(clean)
    comparisons = bench.compare(reps, anchors)
    comparisons["nuisance"] = reps["nuisance"].reshape(len(names), 5, -1)
    scores = {m: {c: values[j] for j, c in enumerate(names)}
              for m, values in comparisons.items()}
    bench.extend(scores, selection)
    return {m: scores[m] for m in METHODS}, corr, aligned_costs(reps, anchors, position)


def describe(arr, cutoff, positions):
    """Rows are repeated constructions from a small set of test tokens."""
    minima = arr.min(-1)
    result = bench.summary(minima, cutoff)
    speakers = np.array([trial[0] for trial in trials()])
    result["speakers"] = {s: bench.summary(minima[speakers == s], cutoff) for s in SPEAKERS}
    if arr.shape[-1] > 1:
        aligned = arr[np.arange(len(arr)), :, positions]
        result["aligned"] = bench.summary(aligned, cutoff)
        near = np.abs(arr[:, 0].argmin(1)-positions) <= 1
        result["near_hits"] = int((near & (minima[:, 0] <= cutoff)).sum())
    return result


def evaluate(samples, selection, mode):
    tokens = {k: token(x, mode) for k, x in samples.items()}
    names = CONDITIONS[mode]
    raw = {m: {c: [] for c in names} for m in METHODS}
    diagnostic = {}
    corr, spans, positions = [], [], []
    for i, trial in enumerate(trials()):
        y, length = block(tokens, trial, i)
        scores, r, oracle = compare_block(y, names, i, selection, trial[3])
        for key, values in oracle.items():
            diagnostic.setdefault(key, []).append(values)
        corr.append(r)
        spans.append(length)
        positions.append(trial[3])
        for method in METHODS:
            for name in names:
                raw[method][name].append(scores[method][name])
        if (i+1) % 90 == 0:
            print(mode, i+1, "blocks processed", flush=True)
    width = vp.FRAME*vp.WIDTH
    positions = np.array(positions)
    spans = np.stack(spans)
    anchor_long = int((spans[:, :3] > width).sum())
    probe_long = int((spans[:, 3:] > width).sum())
    available = bench.LENGTH-positions[:, None]*vp.STEP*vp.FRAME
    report = dict(blocks=len(spans), maximum_template_r=max(corr),
                  copy_flags=np.flatnonzero(np.array(corr) > bench.COPY_LIMIT).tolist(),
                  anchors_longer_than_scan=anchor_long, probes_longer_than_scan=probe_long,
                  probes_truncated=int((spans[:, 3:] > available).sum()),
                  blocks_all_fit=int((spans <= width).all(axis=1).sum()), methods={},
                  raw_aligned={})
    arrays = {"spans": spans, "positions": positions, "max_corr": np.array(corr)}
    for key, data in diagnostic.items():
        report["raw_aligned"][key] = {}
        for j, name in enumerate(names):
            array = np.stack(data)[:, j, :]
            arrays["aligned_"+key+"_"+name] = array
            ranking = bench.summary(array, -np.inf)
            report["raw_aligned"][key][name] = {
                k: ranking[k] for k in ("blocks", "wins", "ties", "top")}
    for method in METHODS:
        cutoff = selection["selection"][method]["cutoff"]
        item = dict(cutoff=cutoff, conditions={})
        for name in names:
            scores = np.stack(raw[method][name])
            arrays[method+"_"+name] = scores
            item["conditions"][name] = describe(scores, cutoff, positions)
        if mode == "fixed":
            pooled = np.concatenate([arrays[method+"_"+c].min(-1) for c in bench.DEGRADED])
            item["degraded"] = bench.summary(pooled, cutoff)
        report["methods"][method] = item
    return report, arrays


def analyze(replication=False):
    lock = bench.BASE/"develop"/"selection.json"
    selection = bench.load_lock(lock, bench.code_digest())
    if not replication and selection["selection_sha256"] != LOCK:
        raise ValueError("Development lock differs. Use --replication for a separate local rerun.")
    if (selection["original"], selection["method"]) != METHODS[:2]:
        raise ValueError("New development data selected a different detector.")
    output = OUT/"replication" if replication else OUT
    output.mkdir(parents=True, exist_ok=True)
    samples, digest = load_samples(SOURCE)
    if digest != PCM_LOCK:
        raise ValueError("FSDD fixture mismatch")
    results = dict(pcm_sha256=digest, selection_sha256=selection["selection_sha256"],
                   bench_sha256=bench.code_digest(), seed=SEED, roles=bench.ROLES,
                   source_sha256=hashlib.sha256(Path(__file__).read_text(encoding="utf8").encode()).hexdigest(),
                   tokens=len(samples), speakers=SPEAKERS, modes={},
                   limitations="Each test voice reuses ten single digit recordings. "
                               "Synthetic joins lack natural coarticulation. Fixed durations can "
                               "introduce artifacts. Native durations can exceed the aperture. "
                               "Shared tokens, rooms and conditions make trials dependent.")
    for mode in CONDITIONS:
        report, arrays = evaluate(samples, selection, mode)
        results["modes"][mode] = report
        np.savez_compressed(output/(mode+".npz"), **arrays)
        for method in METHODS:
            item = report["methods"][method]
            print(mode, method,
                  {c: (v["hits"], v["false"], v["top"]) for c, v in item["conditions"].items()},
                  flush=True)
    (output/"report.json").write_text(json.dumps(results, indent=2, allow_nan=False)+"\n",
                                      encoding="utf8")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replication", action="store_true",
                        help="Keep results from a different local development lock separate.")
    analyze(parser.parse_args().replication)
