"""Cross-topic prediction on published spoken Naija annotations.

Run python -B scripts/vocal_naija.py from the repository root. Reads only
the privately filtered tags.csv with the specified normalized digest.
Source: NaijaSynCor (Bernard Caron and collaborators), SUD_Naija-NSC.
https://github.com/surfacesyntacticud/SUD_Naija-NSC/tree/9154de49d9d33503eacbecdd1d264ea71fe0c8a1
CC BY-SA 4.0. Selection and column transformations are in provenance.json.

Use the existing eight-category order predictor unchanged. The labels here
are grammatical annotations and absolute word-duration bands. Neither
represents acoustic clusters, transcriptions inferred by a model or audio.
"""
from collections import Counter, defaultdict
import argparse
import csv
from dataclasses import dataclass
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path

import numpy as np

import vocal_bin_skeptic as order

SOURCE = Path("data/references/controls/timing/naija/tags.csv")
SHA = "1c77002858a0e5e452e292810c498a260fe79fb23694736dae3cd4db5c4630c8"
DEST = Path("data/analysis/vocal/naija_order.json")
SEED, DRAWS = 512012, 9999
GROUPS = (("NOUN", "PROPN"), ("VERB",), ("AUX", "PART"), ("ADJ", "ADV"),
          ("PRON",), ("DET", "NUM"), ("ADP", "SCONJ", "CCONJ"), ("INTJ",))
TAGS = {tag: k for k, group in enumerate(GROUPS) for tag in group}
LIMITS = (60, 90, 120, 160, 210, 300, 420)
DOMAINS = ("recipe", "other")
FEATURES = ("part_of_speech", "duration")
MODES = ("within", "fixed_ends", "recording_reverse")
METRICS = ("unigram", "pooled_repeat")
OMIT = "PRT_01"  # Preselected on the alignment audit, before scoring.


@dataclass(frozen=True)
class Row:
    recording: str
    domain: str
    utterance: int
    token: int
    speaker: int
    tag: str
    start: int
    end: int


@dataclass
class Recording:
    name: str
    domain: str
    speaker: int
    runs: tuple
    audit: dict


def partition(rows):
    """Never bridge punctuation, unknown tags, missing time or utterance changes."""
    if not rows:
        raise ValueError("Missing recording")
    first = rows[0]
    audit = Counter(rows=len(rows))
    runs, current = [], []
    previous = None
    for r in rows:
        if ((r.recording, r.domain, r.speaker) != (first.recording, first.domain, first.speaker)
                or r.domain not in DOMAINS or min(r.utterance, r.token, r.speaker)<1):
            raise ValueError("Unexpected recording, topic or speaker")
        if previous and (r.utterance, r.token) <= (previous.utterance, previous.token):
            raise ValueError("Repeated or disordered token ID")
        if r.tag not in TAGS and r.tag not in {"PUNCT", "X"}:
            raise ValueError("Unknown grammar label")
        if r.end < r.start:
            audit["backwards"] += 1
        if not previous or r.utterance != previous.utterance:
            audit["utterances"] += 1
        eligible = r.tag in TAGS and 0 <= r.start < r.end
        if eligible:
            audit["eligible"] += 1
        if current:
            adjacent = (eligible and r.utterance == previous.utterance and
                        r.token == previous.token+1)
            if adjacent and r.start != previous.end:
                audit["discontinuities"] += 1
            if not adjacent or r.start != previous.end:
                runs.append(current)
                current = []
        if eligible:
            current.append((TAGS[r.tag], int(np.searchsorted(LIMITS, r.end-r.start, side="right"))))
        previous = r
    if current:
        runs.append(current)
    audit["singletons"] = sum(len(x)==1 for x in runs)
    runs = tuple(np.array(x, dtype=int) for x in runs if len(x)>1)
    if not runs:
        raise ValueError("No contiguous transitions")
    audit["runs"] = len(runs)
    audit["transitions"] = sum(len(x)-1 for x in runs)
    for j, name in enumerate(FEATURES):
        audit[name+"_interior_variation"] = sum(len(set(x[1:-1,j]))>1 for x in runs)
    return Recording(first.recording, first.domain, first.speaker, runs, dict(audit))


def recordings(rows):
    result = [partition(list(g)) for _, g in groupby(rows, key=lambda x: x.recording)]
    if (not result or len(set(r.name for r in result)) != len(result)
            or len(set(r.speaker for r in result)) != len(result)):
        raise ValueError("Recording or speaker repeated between files")
    if set(r.domain for r in result) != set(DOMAINS):
        raise ValueError("Need recordings of both topics")
    return result


def load(path):
    if sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() != SHA:
        raise ValueError("Unexpected filtered input version")
    with path.open(encoding="utf-8", newline="") as f:
        return recordings(Row(x["recording"], x["domain"], int(x["utterance"]),
                              int(x["token"]), int(x["speaker"]), x["tag"],
                              int(x["start_ms"]), int(x["end_ms"])) for x in csv.DictReader(f))


def observed(recs):
    """One 8x8 matrix per recording and feature."""
    return np.array([[order.observed([x[:, j] for x in r.runs])
                      for r in recs] for j in range(2)])


def metrics(tables, recipes):
    """Train once on the source topic, score the other recording by recording."""
    result = []
    for train in (recipes, ~recipes):
        fitted = tables[..., train, :, :].sum(-3, keepdims=True)
        held = tables[..., ~train, :, :]
        result.append(order.gains(np.broadcast_to(fitted, held.shape), held))
    return result


def shuffled(recs, mode, n, rng):
    """Identical index permutations for grammatical classes and time bands."""
    if mode not in MODES[:2]:
        raise ValueError("Unknown permutation")
    out = np.empty((n, 2, len(recs), 8, 8), dtype=np.int32)
    state = rng.bit_generator.state
    for j in range(2):
        rng.bit_generator.state = state
        for i, r in enumerate(recs):
            out[:, j, i] = order.randomized([x[:, j] for x in r.runs], mode, n, rng)
    return out


def reversals(truth):
    """Flip order of all runs together in a recording. Never reverse audio."""
    k = truth.shape[1]
    if k>12:
        raise ValueError("Too many recordings for exact reversal")
    flags = (np.arange(2**k)[:, None] >> np.arange(k)) & 1
    return np.where(flags[:, None, :, None, None], truth.swapaxes(-1, -2), truth)


def macro(tables, recs):
    """Both topics, equal recording weight within each direction."""
    recipes = np.array([r.domain == "recipe" for r in recs])
    return np.stack([x.mean(-2) for x in metrics(tables, recipes)], axis=-2)


def analyze(recs, draws=DRAWS, seed=SEED, omit=OMIT):
    if order.K != len(GROUPS) or draws<1:
        raise ValueError("Expected frozen eight-label predictor and positive draws")
    masks = {"all": np.ones(len(recs), bool),
             "delete_recording": np.array([r.name != omit for r in recs])}
    panel = {k: [r for r, ok in zip(recs, keep) if ok] for k, keep in masks.items()}
    if (len(panel["delete_recording"]) != len(recs)-1 or
            set(r.domain for r in panel["delete_recording"]) != set(DOMAINS)):
        raise ValueError("Deletion must remove one recording and retain both domains")
    truth = observed(recs)
    tests = []
    for index, mode in enumerate(MODES):
        rng = np.random.default_rng([seed, index])
        null = defaultdict(list)
        exact = mode == "recording_reverse"
        if exact:
            for k, keep in masks.items():
                null[k].append(macro(reversals(truth[:, keep]), panel[k]))
        else:
            for at in range(0, draws, 400):
                batch = shuffled(recs, mode, min(draws-at,400), rng)
                for k, keep in masks.items():
                    null[k].append(macro(batch[:, :, keep], panel[k]))
        for k, keep in masks.items():
            actual = metrics(truth[:, keep], np.array([r.domain=="recipe" for r in panel[k]]))
            bank = np.concatenate(null[k])
            for j, f in enumerate(FEATURES):
                for d, topic in enumerate(DOMAINS):
                    ids = [r.name for r in panel[k] if r.domain != topic]
                    for t, label in enumerate(METRICS):
                        gains = actual[d][j, :, t]
                        obs = float(gains.mean())
                        x = bank[:, j, d, t]
                        tail = int(np.sum(x >= obs-1e-10))
                        add = 0 if exact else 1
                        tests.append({"panel": k, "train": topic, "test": DOMAINS[1-d],
                                      "feature": f, "baseline": label, "null": mode,
                                      "recording_bits": dict(zip(ids, gains.tolist())),
                                      "positive": int(np.sum(gains>1e-10)), "bits": obs,
                                      "null_median": float(np.median(x)), "exact": exact,
                                      "draws": len(x), "at_or_above": tail,
                                      "tail": (tail+add)/(len(x)+add)})
    upper = 0.
    for i, row in enumerate(sorted(tests, key=lambda x: x["tail"])):
        upper = min(1., max(upper, (len(tests)-i)*row["tail"]))
        row["holm"] = upper
    return {
        "seed": seed, "omit": omit, "tag_groups": GROUPS, "duration_thresholds_ms": LIMITS,
        "audit": {r.name: dict(r.audit, domain=r.domain) for r in recs},
        "tests": tests,
        "interpretation": [
            "Explicit grammatical annotations and timing bands are separate control sequences.",
            "No field recordings, sounds, translations or text were used as predictor inputs.",
            "Source topic trains the existing eight-class order model, target recordings each count once.",
            "Speaker identifiers are distinct. Actual independence of people cannot be verified.",
            "Drop punctuation, X, invalid times and singletons. Split on any missing adjacency or time gap.",
            "Duration bin edges go to the higher band. Timing precision was not verified against audio.",
            "Within changes order within runs. Fixed_ends preserves first and last as well.",
            "Exact reversal flips complete recordings. Refit each draw. All tests adjusted together.",
            "Order in curated language labels cannot establish language or meaning in acoustic clusters.",
        ],
    }


def run(draws=DRAWS):
    report = analyze(load(SOURCE), draws)
    report["sha256_lf"] = SHA
    DEST.parent.mkdir(parents=True, exist_ok=True)
    DEST.write_text(json.dumps(report, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    for row in report["tests"]:
        if row["baseline"]=="pooled_repeat":
            print(row["panel"], row["train"], row["feature"], row["null"],
                  "bits %.5f null %.5f Holm %.6f positive %d" %
                  (row["bits"], row["null_median"], row["holm"], row["positive"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--draws", type=int, default=DRAWS)
    run(parser.parse_args().draws)
