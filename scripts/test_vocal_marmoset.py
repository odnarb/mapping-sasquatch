"""Offline checks for the marmoset order control. No project data required."""
from collections import Counter, defaultdict
import csv
from dataclasses import replace
from itertools import permutations
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

import vocal_marmoset as m


def fixture():
    rows = []
    for u in "ab":
        for v in "cd":
            for caller, other in ((u, v), (v, u)):
                rows.append(m.Bout(str(len(rows)), caller, other, "before", 1, "AAP"))
    rows.append(m.Bout("extra", "a", "c", "after", 2, "KPAAPP", copies=2))
    return rows


def matrix(row):
    return np.bincount(m.edges(row.word), minlength=m.BINS).reshape(m.K, m.K)


class MarmosetTests(unittest.TestCase):
    def test_load_ties_only_consistent_files(self):
        header = ("0", "focal ID", "conspecific_ID", "stage", "session_number",
                  "true_sequence", "sequence_length", "sequence_id", "source_row")
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"test.csv"
            def check(other, word):
                with path.open("w", newline="") as stream:
                    writer = csv.writer(stream)
                    writer.writerow(header)
                    writer.writerow(["one", "a", "b", "before", "1.0", "AP", 2, 0, 1])
                    writer.writerow(["one", "a", other, "before", "1.0", word, 2, 1, 2])
                return m.load(path)
            self.assertEqual(check("b", "AP"), (m.Bout("one", "a", "b", "before", 1, "AP", 2),))
            for other, word in (("b", "PA"), ("a", "AP"), ("c", "AP"), ("b", "AX")):
                with self.assertRaises(ValueError):
                    check(other, word)

    def test_no_test_animals_in_training_and_each_bout_scored_once(self):
        rows = fixture()
        for kind in ("subject", "dyad"):
            held, train, test = m.folds(rows, kind)
            np.testing.assert_array_equal(test.sum(0), np.ones(len(rows)))
            for key, a, b in zip(held, train, test):
                self.assertTrue(a.any() and b.any())
                for row, training, testing in zip(rows, a, b):
                    self.assertEqual(training, set(key).isdisjoint(row.dyad))
                    self.assertEqual(testing, row.caller in key if kind == "subject" else row.dyad == key)
        with self.assertRaises(ValueError):
            m.folds(rows[:2], "dyad")

    def test_conditional_sampler_matches_brute_force_including_multiplicities(self):
        for word in ("A", "AAAA", "APPAP", "AAKKPA", "AKPRAA", "APAKKAP"):
            for fix in (False, True):
                def diag(w):
                    return Counter(a for a, b in zip(w, w[1:]) if a == b)
                brute = Counter()
                for w in set(permutations(word)):
                    if fix and (w[0], w[-1]) != (word[0], word[-1]):
                        continue
                    if diag(w) == diag(word):
                        brute[tuple(sorted(m.edges(w)))] += 1
                exact = Counter(map(tuple, m.run_choices(word, fix)))
                # Each run order has the same number of possible run lengths.
                self.assertEqual(set(brute), set(exact))
                for k in brute:
                    self.assertEqual(brute[k] * sum(exact.values()), exact[k] * sum(brute.values()))
        self.assertFalse(m.movable("APPAAPA", "runs_and_ends"))
        self.assertTrue(m.movable("AKPA", "runs_and_ends"))

    def test_dyad_reversal_is_exhaustive_and_synchronized(self):
        rows = fixture()
        batch = m.permutations(rows, "dyad_reverse", 16, None)
        self.assertEqual(len(np.unique(batch, axis=0)), 16)
        np.testing.assert_array_equal(batch[0], np.concatenate([m.edges(r.word) for r in rows]))
        for draw in batch:
            flags = defaultdict(set)
            at = 0
            for row in rows:
                obs = draw[at:at + len(row.word)-1]
                flags[row.dyad].add(np.array_equal(obs, m.edges(row.word)))
                at += len(obs)
            self.assertTrue(all(len(f) == 1 for f in flags.values()))

    def test_models_normalized_and_identical_repeat_probabilities(self):
        x = np.zeros((2, m.K, m.K))
        x[1, 0, 0] = 15
        x[1, 2, 0] = 4
        base, repeat, full = m.models(x)
        for model in (base, repeat, full):
            self.assertTrue((model > 0).all())
            np.testing.assert_allclose(model.sum(-1), 1)
        np.testing.assert_allclose(np.diagonal(repeat, axis1=1, axis2=2),
                                   np.diagonal(full, axis1=1, axis2=2))

    def test_optimized_score_matches_direct_session_means(self):
        rows = fixture()
        batch = np.concatenate([m.edges(r.word) for r in rows])[None, :]
        scores = m.Design(rows).scores(batch)
        for (copies, kind), result in scores.items():
            _, train, test = m.folds(rows, kind)
            for f, (a, b) in enumerate(zip(train, test)):
                def counted(row):
                    return (row.copies if copies else 1) * matrix(row)
                fitted = sum(counted(r) for r, take in zip(rows, a) if take)
                base, simple, full = m.models(fitted)
                held = defaultdict(int)
                for r, take in zip(rows, b):
                    if take:
                        held[r.recording] += counted(r)
                direct = np.mean([(mat*np.log2(full/simple)).sum()/mat.sum()
                                  for mat in held.values()])
                self.assertAlmostEqual(result[0, f, 2], direct)
                self.assertAlmostEqual(result[0, f, 0], sum(result[0, f, 1:]))

    def test_constant_sequences_have_conservative_tails(self):
        rows = [replace(r, word="AAA") for r in fixture()]
        report = m.analyze(rows, draws=3)
        self.assertEqual(len(report["tests"]), 24)
        for test in report["tests"]:
            self.assertEqual(test["tail"], 1.)
            self.assertEqual(test["holm"], 1.)
            self.assertEqual(test["draws"], 16 if test["exact"] else 3)

    def test_block_deletions_and_reproducibility(self):
        rows = fixture()
        rows[-1] = replace(rows[-1], word="AKPA")
        first = m.analyze(rows, draws=5)
        self.assertEqual(first, m.analyze(rows, draws=5))
        self.assertEqual(first["movable_transition_tables"]["runs_and_ends"]["files"], 1)
        stress = first["runs_and_ends_deletions_once_per_filename"]
        self.assertEqual(len(stress), 2)  # Dropping an animal would leave too few dyads.
        self.assertTrue(all(abs(x["excess_over_null_median"]) < 1e-12 for x in stress))
        self.assertTrue(all(t["tail"] <= t["holm"] <= 1 for t in first["tests"]))


if __name__ == "__main__":
    unittest.main()
