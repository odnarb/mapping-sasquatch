"""Synthetic-only tests for aligned grammatical controls."""
from dataclasses import replace
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

import vocal_naija as n
import vocal_bin_order as original


def fixture():
    rows = []
    for i, name in enumerate(["a", "b", "c", "d"]):
        for k in range(i+1):
            at = 1000*k
            for j in range(5):
                end = at + (53, 60, 120, 209, 420)[j]
                tags = ("NOUN", "VERB", "PRON", "ADP", "INTJ")
                rows.append(n.Row(name, n.DOMAINS[i//2], k+1, j+1, i+1, tags[j], at, end))
                at = end
    return rows


class NaijaTests(unittest.TestCase):
    def test_splits_tags_gaps_and_utterance_edges(self):
        rows = fixture()[:5]
        clean = n.partition(rows)
        np.testing.assert_array_equal(clean.runs[0][:, 1], [0, 1, 3, 4, 7])
        for tag in ("PUNCT", "X"):
            split = n.partition([*rows[:2], replace(rows[2], tag=tag), *rows[3:]])
            self.assertEqual([len(x) for x in split.runs], [2, 2])
        for start in (110, 114):
            split = n.partition([*rows[:2], replace(rows[2], start=start), *rows[3:]])
            self.assertEqual([len(x) for x in split.runs], [2, 3])
            self.assertEqual(split.audit["discontinuities"], 1)
        bad = n.partition([*rows[:2], replace(rows[2], end=0), *rows[3:]])
        self.assertEqual(bad.audit["backwards"], 1)
        self.assertEqual(bad.audit["transitions"], 2)
        self.assertEqual(n.recordings(fixture())[1].audit["transitions"], 8)

    def test_reject_identity_and_unrecognized_annotation(self):
        rows = fixture()
        with self.assertRaises(ValueError):
            n.recordings([replace(r, speaker=1) for r in rows])
        with self.assertRaises(ValueError):
            n.recordings([rows[0], *rows])
        with self.assertRaises(ValueError):
            n.recordings([replace(rows[0], tag="other"), *rows[1:]])
        with self.assertRaises(ValueError):
            n.recordings(rows[:5])
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"table.csv"
            path.write_text("unexpected")
            with self.assertRaises(ValueError):
                n.load(path)

    def test_scores_match_frozen_predictor_equal_recording_weights(self):
        recs = n.recordings(fixture())
        # Vary the duration order in just the heaviest held-out file.
        recs[-1].runs[0][:, 1] = recs[-1].runs[0][::-1, 1]
        record_tables = n.observed(recs)
        result = n.macro(record_tables, recs)
        for f, d in product(range(2), repeat=2):
            def counts(train):
                return original.tables([x[:, f] for r in train for x in r.runs],
                                       8, 0, np.random.default_rng(1), "fixed_ends")
            src = counts([r for r in recs if r.domain==n.DOMAINS[d]])
            truth = [original.predict(src, counts([r]))[0, :2] for r in recs
                     if r.domain!=n.DOMAINS[d]]
            np.testing.assert_allclose(result[f, d], np.mean(truth, axis=0))

    def test_synchronized_randomization_and_preserved_margins(self):
        recs = n.recordings(fixture())
        for r in recs:
            for x in r.runs:
                x[:, 1] = x[:, 0]
        truth = n.observed(recs)
        for mode in ("within", "fixed_ends"):
            shuffled = n.shuffled(recs, mode, 15, np.random.default_rng(36))
            np.testing.assert_array_equal(shuffled[:, 0], shuffled[:, 1])
            self.assertTrue(np.any(shuffled!=truth))
            if mode == "fixed_ends":
                for axis in (-1, -2):
                    self.assertTrue((shuffled.sum(axis)==truth.sum(axis)).all())

    def test_recording_level_reversal_and_adjustment(self):
        recs = n.recordings(fixture())
        tables = n.observed(recs)
        bank = n.reversals(tables)
        self.assertEqual(len(bank), 16)
        np.testing.assert_array_equal(bank[0], tables)
        np.testing.assert_array_equal(bank[-1], tables.swapaxes(-1, -2))
        np.testing.assert_array_equal(bank[2, :, 1], tables[:, 1].swapaxes(-1, -2))
        np.testing.assert_array_equal(bank[2, :, 2], tables[:, 2])
        r = n.analyze(recs, draws=19, omit="a")
        self.assertEqual(r, n.analyze(recs, draws=19, omit="a"))
        self.assertEqual(len(r["tests"]), 48)
        prev = 0.
        for j, x in enumerate(sorted(r["tests"], key=lambda t:t["tail"])):
            if x["exact"]:
                self.assertEqual(x["draws"], 16 if x["panel"]=="all" else 8)
            self.assertGreater(x["tail"], 0.)
            prev = min(1., max(prev, (48-j)*x["tail"]))
            self.assertEqual(x["holm"], prev)


if __name__ == "__main__":
    unittest.main()
