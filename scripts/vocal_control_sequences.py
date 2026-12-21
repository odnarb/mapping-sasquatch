"""Can coarse acoustic sequences predict the next event in known controls?

Run python -B scripts/vocal_control_sequences.py from the checkout root.
Requires the private ESC-50 subset, hdn readings, rate0 Zira fixtures and
the in-tree pulse generator. Reads no candidate field or listening data.
See local source manifests for per-recording rights and attribution.

Four spectral states are arbitrary, re-learned in each source-out fold.
Each randomization permutes each clip once across all folds and re-fits
the count models on the permuted training sequences. The codebook depends
only on unordered training spectra. Tail areas refer to specific symmetry
assumptions. Natural calls, edits and smooth processes can all violate them.
"""
from dataclasses import dataclass, replace
import hashlib
import json

import numpy as np

import vocal_benchmark
from vocal_scan import HOP, SR, OUT, ROOT, decode
from vocal_segment_controls import _train, challenge, score
from vocal_segments import WIN, candidates, envelopes, rows, spectral_centers, time_s

BASE = ROOT / "controls"
DEST = OUT / "segments" / "control_sequences.json"
K = 4
SEED = 202612211
SHUFFLES = 1999
GAP_MS = (160, 240, 360)
TASKS = {
    "transition": ("shuffle", False),
    "position": ("shuffle", True),
    "transition_fixed_ends": ("interior", False),
    "transition_reverse": ("reverse", False),
    "gap_transition": ("gaps", False),
}


@dataclass
class Clip:
    name: str
    group: str
    digest: str
    spectra: np.ndarray
    gaps: np.ndarray
    pcm: bytes = b""
    centers: tuple = ()


def extract(name, group, audio, centers_s=None):
    bands, power = envelopes(audio)
    if centers_s is None:
        peaks = np.array([i for i, _ in candidates(bands["mid"], 4)], dtype=int)
    else:  # Wordless positive control only.
        peaks = np.rint((np.asarray(centers_s) * SR - WIN/2) / HOP).astype(int)
    return sample_frames(name, group, audio, power, peaks)


def sample_frames(name, group, audio, power, peaks):
    # A single 30 ms Hann frame per peak. Minimum peak spacing is 80 ms.
    p = power[peaks]
    x = np.sqrt(p / np.maximum(p.sum(1, keepdims=True), 1e-30))
    gap_ms = np.diff(peaks) * HOP * 1000 / SR
    pcm = np.asarray(audio, dtype="<f4").tobytes()
    return Clip(name, group, hashlib.sha256(pcm).hexdigest(), x,
                np.searchsorted(GAP_MS, gap_ms, side="right"), pcm, tuple(peaks))


def frame_copies(clips):
    """Screen complete 30 ms analysis frames against all offsets in other groups.

    Byte identity after decoding is sensitive to re-encoding and gain changes.
    Sharing a frame in synthesized speech need not mean an edit.
    """
    copies = []
    for c in clips:
        for peak in c.centers:
            start = int(peak * HOP)
            block = c.pcm[4*start:4*(start + WIN)]
            for other in clips:
                if other.group != c.group and block in other.pcm:
                    copies.append([c.name, start, other.name])
    return copies


def controls():
    """One rate per sentence/seed. Exclude canid edits and hax story duplicates."""
    animals = []
    sources = set()
    base = BASE / "animals"
    for r in rows(base / "provenance.csv"):
        path = (base / r["relative_path"]).resolve()
        path.relative_to(base.resolve())
        if (path.suffix.lower() != ".wav" or not r["creator"].strip()
                or hashlib.sha256(path.read_bytes()).hexdigest() != r["sha256"]
                or r["source_id"] in sources):
            raise ValueError("Invalid or repeated ESC-50 source")
        sources.add(r["source_id"])
        animals.append(extract(path.stem, r["creator"].strip().casefold(), decode(path)))
    if len(animals) != 30:
        raise ValueError("Expected the 30-source ESC-50 subset")
    yield "esc50_creator", animals

    readings = []
    for story in ("0002", "0004", "0005", "0006"):
        original = story == "0002"
        folder = BASE / "haida" / "hdn" if original else BASE / "haida_negatives" / "hdn" / story
        for i in range(2, 17 if original else 12):
            readings.append(extract(f"{story}/{i:02d}", story, decode(folder / f"{i:02d}.mp3")))
    yield "hdn_story", readings

    yield "zira_sentence", [
        extract(f"rate0-{i:02d}", str(i), decode(vocal_benchmark.BASE / f"rate0-{i:02d}.wav"))
        for i in range(len(vocal_benchmark.SENTENCES))]

    pulses = [extract(name, name.split("_")[-1], audio)
              for name, audio, _ in challenge() if name.startswith("jitter_140_")]
    yield "pulses_seed", pulses
    # Paired negative control. The same measured features, scrambled before fitting.
    rng = np.random.default_rng(SEED + 1)
    yield "pulses_scrambled", [replace(c, spectra=rng.permutation(c.spectra),
                                       gaps=rng.permutation(c.gaps)) for c in pulses]


def assign(x, centers):
    dist = ((x[:, None] - centers) ** 2).sum(axis=2)
    return dist.argmin(axis=1)


def codebook(x):
    """Deterministic farthest-first Lloyd iterations on Hellinger coordinates."""
    x = x[np.lexsort(x.T)]  # Even initialization is invariant to event order.
    centers = [x[np.argmin(((x - x.mean(0))**2).sum(1))]]
    distance = np.full(len(x), np.inf)
    for _ in range(1, K):
        distance = np.minimum(distance, ((x - centers[-1])**2).sum(1))
        if distance.max() <= 0:
            raise ValueError("Not enough distinct training spectra")
        centers.append(x[distance.argmax()])
    centers = np.array(centers)
    for _ in range(40):
        state = assign(x, centers)
        new = np.array([x[state == j].mean(0) if np.any(state == j) else centers[j]
                        for j in range(K)])
        if np.array_equal(centers, new):
            break
        centers = new
    return centers


def folds(clips):
    groups = sorted({c.group for c in clips})
    if len(groups) < 2:
        raise ValueError("Need at least two eligible groups")
    for group in groups:
        train = [i for i, c in enumerate(clips) if c.group != group]
        test = [i for i, c in enumerate(clips) if c.group == group]
        centers = codebook(np.vstack([clips[i].spectra for i in train]))
        yield train, test, [assign(c.spectra, centers) for c in clips]


def permutations(n, mode, repeats, rng):
    """Row zero is observed order. Reversals retain all undirected adjacencies."""
    order = np.tile(np.arange(n), (repeats + 1, 1))
    if mode == "reverse":
        reverse = rng.integers(2, size=repeats).astype(bool)
        order[1:][reverse] = np.arange(n)[::-1]
    elif mode in ("shuffle", "interior", "gaps"):
        target = order[1:, 1:-1] if mode == "interior" else order[1:]
        rng.permuted(target, axis=1, out=target)
    else:
        raise ValueError(mode)
    return order


def pairs(seq, position):
    """Keep transitions inside clips. Use the same targets in both predictors."""
    if position:
        context = np.ones_like(seq)
        context[:, 0], context[:, -1] = 0, 2
        return context * K + seq
    return seq[:, :-1] * K + seq[:, 1:]


def gain(train, position):
    """Log predictive ratio per context/state, each row an independent fit."""
    m = (3 if position else K) * K
    ids = train + m * np.arange(len(train))[:, None]
    counts = np.bincount(ids.ravel(), minlength=m*len(train)).reshape(len(train), -1, K)
    # A half count per state for the marginal. Shrink each row toward that
    # marginal with two pseudo-events, giving zero gain for unseen contexts.
    totals = counts.sum(1, keepdims=True)
    base = (totals + .5) / (totals.sum(2, keepdims=True) + .5*K)
    predicted = (counts + 2*base) / (counts.sum(2, keepdims=True) + 2)
    return np.log2(predicted / base).reshape(len(train), m)


def score_cv(clips, folds_data, mode, position, repeats, rng):
    # Share the same permutation per clip between overlapping training folds.
    is_gap = mode == "gaps"
    order = [permutations(len(c.spectra) - int(is_gap), mode, repeats, rng) for c in clips]
    scores = []
    for train, test, labels in folds_data:
        enc = [pairs((c.gaps if is_gap else labels[i])[order[i]], position)
               for i, c in enumerate(clips)]
        ratio = gain(np.hstack([enc[i] for i in train]), position)
        held = [np.take_along_axis(ratio, enc[i], axis=1).mean(1) for i in test]
        scores.append(np.mean(held, axis=0))
    return np.array(scores)


def summarize(scores):
    values = scores.mean(axis=0)
    observed, null = values[0], values[1:]
    return dict(bits=float(observed), null_mean=float(null.mean()),
                excess=float(observed - null.mean()),
                null_95=float(np.quantile(null, .95)),
                positive_groups=int(np.sum(scores[:, 0] > 0)),
                group_bits=scores[:, 0].tolist(),
                tail=float((1 + np.sum(null >= observed - 1e-12)) / len(values)))


def repeats_in_test(cv):
    """Descriptive held transitions, pooled here rather than group-averaged."""
    total = same = constant = 0
    expected = 0.
    for _, test, labels in cv:
        for i in test:
            seq = labels[i]
            n = np.bincount(seq)
            constant += int(np.count_nonzero(n) == 1)
            total += len(seq) - 1
            same += int((seq[1:] == seq[:-1]).sum())
            expected += float((n * (n - 1)).sum() / len(seq))
    return dict(constant_clips=constant, transitions=total, same=same,
                expected_same_under_shuffle=expected)


def pulse_loss(repeats=999):
    """Post-hoc check on known centers. No extra hypothesis tests.

    Keep the full-center training codebook fixed for each held seed. Re-fit
    the transition counts after dropping missed events or dropping the same
    number of random events in order. This isolates omission from peak jitter.
    """
    full, selected, adjacent = [], [], 0
    rng = np.random.default_rng(SEED + 2)
    orders = []
    for name, audio, known in challenge():
        if not name.startswith("jitter_140_"):
            continue
        group = name.split("_")[-1]
        truth = extract(name, group, audio, known)
        detected = extract(name, group, audio)
        t = (np.array(detected.centers) * HOP + WIN/2) / SR
        delta = np.abs(t[:, None] - known[None, :])
        ids = delta.argmin(1)
        if (delta.min(1) > .050).any() or (np.diff(ids) <= 0).any():
            raise ValueError("Cannot isolate omissions without unique detections within 50 ms")
        full.append(truth)
        selected.append(len(ids))
        adjacent += int((np.diff(ids) == 1).sum())
        # Sorted samples without replacement preserve the surviving order.
        perm = permutations(len(known), "shuffle", repeats, rng)
        perm[0, :len(ids)] = ids
        orders.append(np.sort(perm[:, :len(ids)], axis=1))
    cv = list(folds(full))
    all_scores = score_cv(full, cv, "shuffle", False, 0, rng)
    scores = []
    for train, test, labels in cv:
        enc = [pairs(label[o], False) for label, o in zip(labels, orders)]
        ratio = gain(np.hstack([enc[i] for i in train]), False)
        scores.append(np.take_along_axis(ratio, enc[test[0]], axis=1).mean(1))
    mean = np.mean(scores, axis=0)
    return dict(known=sum(len(c.spectra) for c in full), matched=sum(selected),
                consecutive_pairs=adjacent, observed_pairs=sum(selected)-len(selected),
                all_bits=float(all_scores.mean()), at_detected_subset_bits=float(mean[0]),
                random_thinning_repeats=repeats, random_thinning_mean=float(mean[1:].mean()),
                random_thinning_5_95=np.quantile(mean[1:], [.05, .95]).tolist())


def adjacency(truth, times):
    """Count only detected neighbors matching consecutive true pulses."""
    matches = score(truth, times)["matches"]
    ix = {t: i for i, t in enumerate(truth)}
    ids = {observed: ix[actual] for actual, observed in matches}
    adjacent = sum(1 for a, b in zip(times, times[1:])
                   if a in ids and b in ids and ids[b] == ids[a] + 1)
    return np.array([len(truth), len(times), len(matches), len(truth) - 1,
                     max(0, len(times) - 1), adjacent])


def transition_bits(clips):
    if len(clips) < 2:
        return None, None
    held = score_cv(clips, folds(clips), "shuffle", False, 0, np.random.default_rng(SEED))
    return float(held.mean()), int(np.sum(held > 0))


def pulse_detectors(interval_ms, seeds=range(6200, 6220)):
    """Fresh paired seeds. Fixed detectors. 12 dB whole-clip SNR as in challenge.

    Detection counts and adjacency use all clips. Paired transition gains use
    seeds with >=4 events in every arm. The arm-specific sensitivity uses
    each arm's own eligible seeds. Codebooks are re-learned within each arm.
    This descriptive sensitivity check performs no new hypothesis tests.
    """
    clips, stats = {}, {}
    for seed in seeds:
        audio, truth = _train("voiced", interval_ms / 1000, seed)
        noise = np.random.default_rng(seed + 1000).standard_normal(len(audio))
        audio += noise * np.linalg.norm(audio) / np.linalg.norm(noise) * 10**(-12 / 20)
        audio *= .9 / np.max(np.abs(audio))
        bands, power = envelopes(audio)
        times = dict(oracle=truth, mid4=[time_s(i) for i, _ in candidates(bands["mid"], 4)],
                     mid2=[time_s(i) for i, _ in candidates(bands["mid"], 2)],
                     spectral60=spectral_centers(power), spectral40=spectral_centers(power, .4))
        for method, values in times.items():
            peaks = np.rint((np.asarray(values) * SR - WIN/2) / HOP).astype(int)
            c = sample_frames(str(seed), str(seed), audio, power, peaks)
            clips.setdefault(method, []).append(c)
            stats.setdefault(method, []).append(adjacency(truth, values))
    eligible = {key: {c.group for c in items if len(c.spectra) >= 4}
                for key, items in clips.items()}
    common = set.intersection(*eligible.values())
    results = {}
    for key, items in clips.items():
        paired = [c for c in items if c.group in common]
        row = dict(zip(("truth", "detections", "matched", "true_pairs", "observed_pairs",
                        "adjacent"), np.sum(stats[key], axis=0).tolist()))
        paired_bits, positive = transition_bits(paired)
        own_bits = paired_bits if eligible[key] == common else transition_bits(
            [c for c in items if c.group in eligible[key]])[0]
        row.update(eligible=len(eligible[key]), bits=paired_bits, positive_groups=positive,
                   own_eligible_bits=own_bits)
        results[key] = row
    return dict(common_groups=sorted(common), arms=results)


def holm(tests):
    corrected = 0.
    for i, test in enumerate(sorted(tests, key=lambda r: r["tail"])):
        corrected = max(corrected, min(1., (len(tests) - i) * test["tail"]))
        test["holm"] = corrected


def analyze(inputs, repeats=SHUFFLES):
    if len({c.digest for c in inputs}) != len(inputs):
        raise ValueError("Duplicate decoded control")
    clips = [c for c in inputs if len(c.spectra) >= 4]
    cv = list(folds(clips))
    result = dict(clips=len(inputs), peaks=sum(len(c.spectra) for c in inputs),
                  used_clips=len(clips), used_peaks=sum(len(c.spectra) for c in clips),
                  persistence=repeats_in_test(cv), cross_group_exact_frames=frame_copies(clips),
                  groups=[clips[test[0]].group for _, test, _ in cv],
                  manifest=[dict(name=c.name, group=c.group, pcm_sha256=c.digest,
                                 peaks=len(c.spectra)) for c in inputs], tests={})
    for name, (mode, position) in TASKS.items():
        # Reset for each test. Transition and position use identical label shuffles.
        rng = np.random.default_rng(SEED)
        result["tests"][name] = summarize(score_cv(clips, cv, mode, position, repeats, rng))
    return result


def main():
    results = {name: analyze(clips) for name, clips in controls()}
    holm([test for r in results.values() for test in r["tests"].values()])
    report = dict(
        seed=SEED, shuffles=SHUFFLES, states=K, gap_ms=GAP_MS,
        units="4 dB mid peaks. Conditional minus marginal log2 probability per held target. "
              "Mean over targets, then clips, then held groups. Train counts pooled over targets.",
        nulls="Within-clip label or gap shuffle, interior-only shuffle or whole-clip reversal. "
              "One-sided Monte Carlo tails with ties. Holm over all five tests and five sets.",
        limits="Four coarse states learned per fold, no phonetic identities. Require >=4 peaks. "
               "Gaps join peaks, not speaker turns. Rejecting exchangeability can reflect "
               "smoothness, editing, recording conditions or animal calls. Single hdn reader "
               "and synthetic voice. Scrambled pulses reuse the pulse trains. Creator groups "
               "and decoded hashes cannot exclude every partial copy or shared setting.",
        results=results, post_hoc_pulse_loss=pulse_loss(),
        sensitivity_design="20 new paired seeds 6200-6219, 12 dB, same synthesis family. "
                           "50 ms one-to-one tolerance. Counts use every seed. Descriptive "
                           "bits per transition use seeds with >=4 events in every arm. "
                           "Each arm re-learns the codebook holding out each seed in turn. "
                           "own_eligible_bits is an unpaired sensitivity for each arm separately.",
        pulse_detectors={str(ms): pulse_detectors(ms) for ms in (110, 140, 170, 240)})
    DEST.parent.mkdir(parents=True, exist_ok=True)
    DEST.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf8")
    print("Pulse sensitivity", report["post_hoc_pulse_loss"])
    for ms, table in report["pulse_detectors"].items():
        print(ms, "ms", len(table["common_groups"]), "paired seeds")
        for key, arm in table["arms"].items():
            print(f"  {key:12s} hits={arm['matched']}/{arm['detections']} "
                  f"neighbors={arm['adjacent']}/{arm['observed_pairs']} bits={arm['bits']} "
                  f"own={arm['own_eligible_bits']} (n={arm['eligible']})")
    for name, r in results.items():
        print(name, r["used_clips"], "/", r["clips"], len(r["groups"]), "groups",
              r["used_peaks"], "/", r["peaks"], "peaks")
        print("  ", r["persistence"], "exact frame hits", len(r["cross_group_exact_frames"]))
        for task, test in r["tests"].items():
            print(f"  {task:23s} bits={test['bits']:+.4f} null={test['null_mean']:+.4f} "
                  f"positive={test['positive_groups']} tail={test['tail']:.4g} Holm={test['holm']:.4g}")


if __name__ == "__main__":
    main()
