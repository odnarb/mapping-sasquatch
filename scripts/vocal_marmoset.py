"""Offline, file-aware order controls for annotated common marmoset calls.

Run python -B scripts/vocal_marmoset.py from the checkout root. Requires
NumPy and the private CSV listed in SOURCE. No audio or field inputs.
Wewhare, Burkart & Wierucka, doi:10.1016/j.isci.2026.118484. CC BY 4.0
data and preparation recipe (release v1.0.0, data/sequence/) from
https://github.com/Nakul-wewhare/Marmoset-phee-sequence-accodomation

A bout is never connected to another bout. A run is consecutive identical
symbols. The simple model learns a token-specific chance of repeating, then
chooses a different token by pooled destination frequency. The richer model
also learns which different token follows which. Neither infers semantics.
"""
import argparse
import csv
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from functools import lru_cache
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path

import numpy as np

SOURCE = Path("data/references/controls/timing/marmoset/multi_call_sequences_1619.csv")
SHA = "2b96d58c918052db15cb186d244596387b4dc7d7f29fd50504bf4caa79b251fa"
DEST = Path("data/analysis/vocal/marmoset_order.json")
SEED = 221261
DRAWS = 9999
ALPHABET = "AKPRST"  # Six call categories in the published repertoire.
K = len(ALPHABET)
BINS = K * K
MODES = ("counts", "runs", "runs_and_ends", "dyad_reverse")
GAINS = ("full_vs_marginal", "repeat_vs_marginal", "full_vs_repeat")


@dataclass(frozen=True)
class Bout:
    source: str
    caller: str
    other: str
    stage: str
    session: int
    word: str
    copies: int = 1

    @property
    def dyad(self):
        return tuple(sorted((self.caller, self.other)))

    @property
    def recording(self):
        return self.dyad, self.stage, self.session


def load(path):
    """Tie repeated filenames after checking that the annotations agree."""
    sources = {}
    ids, upstream = set(), set()
    with path.open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            row = Bout(r["0"], r["focal ID"], r["conspecific_ID"], r["stage"],
                       int(float(r["session_number"])), r["true_sequence"])
            if (not all((row.source, row.caller, row.other)) or row.caller == row.other
                    or row.session not in range(1, 7) or float(r["session_number"]) != row.session
                    or row.stage not in {"before", "after"}
                    or not 2 <= len(row.word) <= 18 or set(row.word) - set(ALPHABET)
                    or len(row.word) != int(r["sequence_length"])):
                raise ValueError("Invalid session, ID or symbol sequence")
            if r["sequence_id"] in ids or r["source_row"] in upstream:
                raise ValueError("Repeated table identifier")
            ids.add(r["sequence_id"])
            upstream.add(r["source_row"])
            old = sources.get(row.source)
            if old is not None:
                if replace(old, copies=1) != row:
                    raise ValueError("Conflicting annotations under one source ID")
                row = replace(row, copies=old.copies + 1)
            sources[row.source] = row
    if not sources:
        raise ValueError("No sequences")
    return tuple(sources.values())


def folds(rows, kind):
    """Always remove test animals from training in BOTH roles."""
    if kind == "subject":
        held = [(s,) for s in sorted({r.caller for r in rows})]
    elif kind == "dyad":
        held = sorted({r.dyad for r in rows})
    else:
        raise ValueError("Unknown fold scheme")
    train = np.array([[set(h).isdisjoint(r.dyad) for r in rows] for h in held])
    test = np.array([[(r.caller,) == h if kind == "subject" else r.dyad == h
                      for r in rows] for h in held])
    if not train.any(1).all() or not np.all(test.sum(0) == 1):
        raise ValueError("Insufficient disjoint training data or invalid partition")
    return held, train, test


def edges(word):
    x = np.array([ALPHABET.index(c) for c in word], dtype=np.int16)
    return x[:-1] * K + x[1:]


@lru_cache(maxsize=1024)
def run_choices(word, fix_ends):
    """Exact transition-table support conditional on symbol and self-edge counts.

    These constraints fix the number of runs of each symbol. Enumerate every
    valid order of run labels once. Each order admits the same number of
    positive compositions into run lengths, which leave all edge counts
    unchanged. Keep multiplicities of identical tables in the sampling pool.
    """
    runs = [token for token, _ in groupby(word)]
    remaining = Counter(runs)
    repeated = [a + b for a, b in zip(word, word[1:]) if a == b]
    diagonal = [int(edges(pair)[0]) for pair in repeated]
    choices = []

    def visit(prefix):
        if len(prefix) == len(runs):
            choices.append(sorted([*edges(prefix), *diagonal]))
            return
        for symbol in remaining:
            if not remaining[symbol] or prefix.endswith(symbol):
                continue
            if fix_ends and ((not prefix and symbol != word[0]) or
                             (len(prefix) == len(runs) - 1 and symbol != word[-1])):
                continue
            remaining[symbol] -= 1
            visit(prefix + symbol)
            remaining[symbol] += 1

    visit("")
    return np.asarray(choices, dtype=np.int16)


def movable(word, mode):
    """Can a randomization change the sufficient statistic at all?"""
    if mode == "counts":
        return len(set(word)) > 1
    if mode == "dyad_reverse":
        return not np.array_equal(np.sort(edges(word)), np.sort(edges(word[::-1])))
    if mode not in ("runs", "runs_and_ends"):
        raise ValueError("Unknown control")
    x = run_choices(word, mode == "runs_and_ends")
    return bool(np.any(x != x[0]))


def permutations(rows, mode, n, rng, start=0):
    """One column per transition. Repeated files use the same randomized row."""
    groups = {g: i for i, g in enumerate(sorted({r.dyad for r in rows}))}
    if mode == "dyad_reverse":
        flags = (np.arange(start, start + n)[:, None] >> np.arange(len(groups))) & 1
    out = np.empty((n, sum(len(r.word)-1 for r in rows)), dtype=np.int16)
    at = 0
    for row in rows:
        word = row.word
        end = at + len(word) - 1
        if mode == "dyad_reverse":
            pattern = np.stack([edges(word), edges(word[::-1])])
            sample = pattern[flags[:, groups[row.dyad]]]
        elif mode == "counts":
            labels = np.array([ALPHABET.index(c) for c in word], dtype=np.int16)
            sample = labels[rng.random((n, len(labels))).argsort(axis=1)]
            sample = sample[:, :-1] * K + sample[:, 1:]
        elif mode in ("runs", "runs_and_ends"):
            options = run_choices(word, mode == "runs_and_ends")
            sample = options[rng.integers(len(options), size=n)] if len(options) > 1 else options
        else:
            raise ValueError("Unknown control")
        out[:, at:end] = sample
        at = end
    return out


def models(training):
    """Three proper next-symbol probabilities from training counts only."""
    marginal = training.sum(-2, keepdims=True) + .5
    marginal /= marginal.sum(-1, keepdims=True)
    eye = np.eye(K)
    same = ((training * eye).sum(-1, keepdims=True)
            + 4 * (marginal * eye).sum(-1, keepdims=True)) / (training.sum(-1, keepdims=True) + 4)
    switches = training * (1 - eye)
    pooled = (switches.sum(-2, keepdims=True) + .5) * (1 - eye)
    pooled /= pooled.sum(-1, keepdims=True)
    specific = (switches + 4 * pooled) / (switches.sum(-1, keepdims=True) + 4)
    return (np.broadcast_to(marginal, training.shape),
            same * eye + (1 - same) * pooled,
            same * eye + (1 - same) * specific)


class Design:
    """Aggregate transitions within directed sessions before fitting folds."""

    def __init__(self, rows):
        self.lengths = np.array([len(r.word) - 1 for r in rows])
        self.sessions = list(dict.fromkeys((r.caller, r.recording) for r in rows))
        lookup = {key: i for i, key in enumerate(self.sessions)}
        idx = np.array([lookup[r.caller, r.recording] for r in rows])
        self.columns = np.repeat(idx, self.lengths)
        self.copies = np.repeat([r.copies for r in rows], self.lengths)
        self.folds = {}
        self.info = {}
        for kind in ("subject", "dyad"):
            keys, train, test = folds(rows, kind)
            first = np.unique(idx, return_index=True)[1]
            self.info[kind] = [
                {"held_out": list(key), "train_files": int(a.sum()), "test_files": int(b.sum()),
                 "test_recordings": len({rows[i].recording for i in np.flatnonzero(b)})}
                for key, a, b in zip(keys, train, test)
            ]
            for copies in (False, True):
                sizes = np.bincount(self.columns, weights=self.copies if copies else None)
                weights = np.zeros((len(keys), len(self.sessions)))
                for f, selected in enumerate(test[:, first]):
                    recording_totals = defaultdict(int)
                    for j in np.flatnonzero(selected):
                        recording_totals[self.sessions[j][1]] += sizes[j]
                    for j in np.flatnonzero(selected):
                        size = recording_totals[self.sessions[j][1]]
                        weights[f, j] = 1 / (len(recording_totals) * size)
                self.folds[copies, kind] = (train[:, first].astype(float), weights)

    def scores(self, batch, *, primary_only=False):
        """Return per-fold bits per transition, averaging recordings equally."""
        n = len(batch)
        stride = len(self.sessions) * BINS
        indices = batch + self.columns * BINS + np.arange(n)[:, None] * stride
        result = {}
        for copies in ((False,) if primary_only else (False, True)):
            weight = np.tile(self.copies, n) if copies else None
            table = np.bincount(indices.ravel(), weights=weight, minlength=n * stride)
            table = table.reshape(n, -1, BINS).astype(float, copy=False)
            for kind in ("subject", "dyad"):
                train, test = self.folds[copies, kind]
                counts = (train @ table).reshape(n, len(train), K, K)
                target = (test @ table).reshape(counts.shape)
                logs = [(target * np.log2(p)).sum((-1, -2)) for p in models(counts)]
                base, repeat, full = logs
                result[copies, kind] = np.stack((full-base, repeat-base, full-repeat), axis=-1)
        return result


def adjust(tests):
    """Holm over all reported tests, including the as-published sensitivity."""
    previous = 0.0
    for i, row in enumerate(sorted(tests, key=lambda x: x["tail"])):
        previous = min(1.0, max(previous, (len(tests)-i) * row["tail"]))
        row["holm"] = previous


def deletions(rows, changing):
    """Stress-test sparse fixed-endpoint support. Drop complete recordings or animals."""
    removed_sets = []
    for event in sorted({r.recording for r in changing}):
        removed_sets.append(("recording", str(event), [r.recording != event for r in rows]))
    for animal in sorted({r.caller for r in changing}):
        removed_sets.append(("animal_in_either_role", animal, [animal not in r.dyad for r in rows]))
    for level, label, keep in removed_sets:
        subset = [r for r, ok in zip(rows, keep) if ok]
        # Smaller synthetic fixtures can lose the last independent train pair.
        if not subset or any(not any(set(pair).isdisjoint(r.dyad) for r in subset)
                             for pair in {r.dyad for r in subset}):
            continue
        mask = np.repeat(keep, [len(r.word)-1 for r in rows])
        yield level, label, mask, Design(subset)


def sensitivity(rows, changing, samples):
    """Descriptive deletion effects, using identical shuffles on remaining files."""
    result = []
    for level, label, mask, design in deletions(rows, changing):
        gains = defaultdict(list)
        for batch in samples:
            for (_, kind), scores in design.scores(batch[:, mask], primary_only=True).items():
                gains[kind].append(scores[:, :, 2].mean(1))
        for kind, parts in gains.items():
            x = np.concatenate(parts)
            result.append({"unit": level, "omitted": label, "holdout": kind,
                           "bits": float(x[0]),
                           "excess_over_null_median": float(x[0] - np.median(x[1:]))})
    return result


def analyze(rows, draws=DRAWS, seed=SEED):
    if draws < 1:
        raise ValueError("Need positive surrogate count")
    dyads = {r.dyad for r in rows}
    if len(dyads) > 12:
        raise ValueError("Too many dyads for exact reversal")
    design = Design(rows)
    observed_edges = np.concatenate([edges(r.word) for r in rows])[None, :]
    observed = design.scores(observed_edges)
    tests, support = [], {}
    deletion_results = []
    for j, mode in enumerate(MODES):
        exact = mode == "dyad_reverse"
        n = 2 ** len(dyads) if exact else draws
        changing = [r for r in rows if movable(r.word, mode)]
        support[mode] = {"files": len(changing), "recordings": len({r.recording for r in changing}),
                         "callers": len({r.caller for r in changing}),
                         "dyads": len({r.dyad for r in changing})}
        rng = np.random.default_rng([seed, j])
        null = defaultdict(list)
        samples = [observed_edges]
        for i in range(0, n, 256):
            batch = permutations(rows, mode, min(256, n-i), rng, i)
            if mode == "runs_and_ends":
                samples.append(batch)
            for key, gain in design.scores(batch).items():
                null[key].append(gain.mean(1))
        if mode == "runs_and_ends":
            deletion_results = sensitivity(rows, changing, samples)
        for (copies, kind), chunks in null.items():
            null_scores = np.concatenate(chunks)
            # Under stricter controls test only the destination after switching.
            for metric in ((0, 1, 2) if mode == "counts" else (2,)):
                per_fold = observed[copies, kind][0, :, metric]
                value = float(per_fold.mean())
                x = null_scores[:, metric]
                extreme = int(np.sum(x >= value - 1e-10))
                correction = 0 if exact else 1  # Exact enumeration includes identity.
                tests.append({
                    "source_weight": "published" if copies else "once_per_filename",
                    "holdout": kind, "control": mode, "metric": GAINS[metric],
                    "bits": value, "fold_bits": per_fold.tolist(),
                    "positive_folds": int((per_fold > 1e-10).sum()),
                    "excess_over_null_median": float(value - np.median(x)),
                    "null_median": float(np.median(x)), "null_sd": float(x.std()),
                    "tail": (extreme + correction) / (len(x) + correction),
                    "draws": n, "exact": exact, "at_or_above": extreme,
                })
    adjust(tests)
    return {
        "seed": seed, "files": len(rows), "rows": sum(r.copies for r in rows),
        "multi_symbol_files": sum(len(set(r.word)) > 1 for r in rows),
        "three_or_more_symbols": sum(len(set(r.word)) >= 3 for r in rows),
        "tokens_once": sum(len(r.word) for r in rows),
        "tokens_published": sum(len(r.word)*r.copies for r in rows),
        "directed_sessions": len(design.sessions),
        "recordings": len({r.recording for r in rows}), "folds": design.info,
        "movable_transition_tables": support, "tests": tests,
        "runs_and_ends_deletions_once_per_filename": deletion_results,
        "interpretation": [
            "Conditional calibration on curated multiple-element bouts. No semantic labels.",
            "All eligible rows are used, including repertoires below the paper's five-bout threshold.",
            "Each test recording has equal weight per fold. Each fold has equal weight overall.",
            "Training excludes held animals in both roles. Folds share training animals.",
            "Randomizations tie repeated files and refit every model. Counts shuffles inside bouts.",
            "Runs also fixes every symbol's self-edge count. Runs_and_ends fixes endpoints too.",
            "Dyad_reverse flips all sequences together per unordered dyad. Dyads share animals.",
            "Bits are held-out log-score differences. Excess subtracts the surrogate median.",
            "Holm includes both weightings and both holdout schemes. Deletions are descriptive.",
            "Tail areas concern the stated symmetries, not a population of independent animals.",
            "Annotation, call selection, motor constraints and recording context can all induce order.",
        ],
    }


def run(draws=DRAWS):
    actual_digest = sha256(SOURCE.read_bytes()).hexdigest()
    if actual_digest != SHA:
        raise ValueError("Unexpected upstream version or file content")
    report = analyze(load(SOURCE), draws)
    report["sha256"] = actual_digest
    DEST.parent.mkdir(parents=True, exist_ok=True)
    DEST.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print("Movable source files", report["movable_transition_tables"])
    for t in report["tests"]:
        print(t["source_weight"], t["holdout"], t["control"], t["metric"],
              "bits %.5f null %.5f tail %.5f Holm %.5f positive %d" %
              (t["bits"], t["null_median"], t["tail"], t["holm"], t["positive_folds"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--draws", type=int, default=DRAWS)
    run(parser.parse_args().draws)
