"""Stress-test best-window similarity on independent non-speech sweeps.

Run python -B scripts/vocal_decoys.py from the project root. No media inputs.
These are synthetic counterexamples, not field error rates or p-values.
"""
import json

import numpy as np

from vocal_patterns import descriptors
from vocal_scan import OUT, SR

SEED = 20261221
TRIALS = 30
FAMILIES = {"sweeps": (1,), "harmonic_sweeps": (1, 2, 4)}
LEFT = 459
SEARCHES = {132: .68636, 989: .70270}  # Original post-mask maxima, rounded to 5 places.


def synth(seed, seconds, partials):
    """Independent Hann-tapered linear sweeps with no discrete unit sequence."""
    noise, pulses = [np.random.default_rng(s) for s in np.random.SeedSequence(seed).spawn(2)]
    y = noise.standard_normal(round(seconds * SR), dtype=np.float32) * .01
    i = 0
    while i < len(y):
        i += round(SR * pulses.uniform(.1, .9))
        n = round(SR * pulses.uniform(.1, .5))
        if i + n > len(y):
            break
        start, end = pulses.uniform(150, 850, 2)
        t = np.arange(n) / SR
        phase = 2*np.pi*(pulses.random() + start*t + .5*(end-start)*SR/n*t*t)
        tone = sum(np.sin(k*phase)/k for k in partials)
        y[i:i+n] += pulses.uniform(.05, .30)*np.hanning(n)*tone
        i += n
    return y


def eligible(seed, count, partials):
    """Keep the first count qualifying windows, without ranking or resampling."""
    seconds = count / 5 + 5
    for factor in (1, 2, 4):
        _, x = descriptors(synth(seed, seconds * factor, partials))
        if len(x) >= count:
            return x[:count].reshape(count, -1)
    raise ValueError("Not enough eligible windows")


def maxima(seed, partials):
    x = eligible([*seed, 0], LEFT, partials)
    y = eligible([*seed, 1], max(SEARCHES), partials)
    scores = x @ y.T
    # Paired sizes: the smaller search is nested within the larger one.
    peaks = {n: round(float(scores[:, :n].max()), 5) for n in SEARCHES}
    peaks["first"] = round(float(scores[0, 0]), 5)
    return peaks


def summarize(values, threshold):
    pct = np.percentile(values, [0, 25, 50, 75, 100])
    return dict(observed=threshold, met_or_exceeded=sum(v >= threshold for v in values),
                min_q1_median_q3_max=np.round(pct, 5).tolist(), maxima=values)


def main():
    report = dict(seed=SEED, independent_pairs_per_family=TRIALS, numpy=np.__version__,
                  scope="Synthetic stress test only. Search sizes use nested windows in the same track pair.",
                  results={})
    for family_id, (name, partials) in enumerate(FAMILIES.items()):
        runs = [maxima([SEED, family_id, i], partials) for i in range(TRIALS)]
        for n, threshold in SEARCHES.items():
            key = f"{name}_{LEFT}x{n}"
            row = summarize([r[n] for r in runs], threshold)
            first = [r["first"] for r in runs]
            row["first_pairs"] = first
            row["first_at_least_observed"] = sum(x >= threshold for x in first)
            report["results"][key] = row
            print(key, row["min_q1_median_q3_max"], "first vs best",
                  row["first_at_least_observed"], row["met_or_exceeded"], "/", TRIALS, flush=True)
    output = OUT / "controls" / "decoys.json"
    output.parent.mkdir(exist_ok=True, parents=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
