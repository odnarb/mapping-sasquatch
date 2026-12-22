"""No recordings required. Check whole-run sampling and inference boundaries."""
from itertools import permutations
import unittest

import numpy as np

import vocal_naija_sparse as s
import vocal_naija as n


def toy():
    runs = (np.array([[1,2],[3,1],[4,0],[5,0],[6,7]]),
            np.array([[2,4],[0,2]]), np.array([[0,1],[5,4],[6,0]]))
    return [n.Recording(str(i), n.DOMAINS[i//3], i, runs, {}) for i in range(6)]


class SparseTests(unittest.TestCase):
    def test_recording_combinations_and_nonwrapping_windows(self):
        recs = toy()
        groups = list(s.triples(recs, "recipe"))
        self.assertEqual(len(groups), 9)
        self.assertTrue(all(len({r.speaker for r in trip})==3 for trip in groups))
        self.assertTrue(all(x.domain==y.domain!=z.domain for x,y,z in groups))
        rng = np.random.default_rng(341)
        runs = recs[0].runs
        starts = set()
        for _ in range(40):
            sample = s.window(runs, 3, rng)
            start = next(i for i, x in enumerate(runs) if x is sample[0])
            starts.add(start)
            self.assertTrue(all(runs[start+i] is x for i, x in enumerate(sample)))
            self.assertIn(sum(len(x)-1 for x in sample), (3, 4))
        self.assertEqual(starts, {0, 1})
        self.assertEqual(len(s.window(runs, 7, rng)), 3)
        with self.assertRaises(ValueError):
            s.window(runs, 8, rng)
        with self.assertRaises(ValueError):
            list(s.triples([*recs, recs[0]], "recipe"))

    def test_orbit_and_permutation_boundaries(self):
        runs = toy()[0].runs
        for f in range(2):
            brute = len(set(permutations(runs[0][1:-1,f])))
            self.assertEqual(s.orbit(runs, f), brute)
        indices = s.permutations(np.array([5, 2, 3]), 100, np.random.default_rng(321))
        immutable = [0,4,5,6,7,8,9]
        self.assertTrue((indices[:, immutable]==immutable).all())
        self.assertTrue((np.sort(indices)==np.arange(10)).all())
        self.assertEqual(len(np.unique(indices, axis=0)), 6)

    def test_histograms_never_cross_boundaries(self):
        runs = toy()[0].runs
        batches = s.histograms(runs, 39, np.random.default_rng(981))
        self.assertEqual(batches.shape, (41,2,8,8))
        for f in range(2):
            truth = n.order.observed([r[:, f] for r in runs])
            np.testing.assert_array_equal(truth, batches[0,f])
            for k in (-1, -2):
                self.assertTrue((batches[:,f].sum(k)==truth.sum(k)).all())
        self.assertTrue((batches.sum((-1,-2))==7).all())

    def test_permutation_tails_match_direct_prediction(self):
        rng = np.random.default_rng(911)
        runs = toy()[0].runs
        train, test = (s.histograms(seq, 39, rng) for seq in (runs+runs, runs))
        for fixed in (False, True):
            sample, tails = s.evaluate(train, test, fixed)
            direct = np.array([n.order.gains(train[0] if fixed else train[i], row)[:, 1]
                               for i, row in enumerate(test)])
            np.testing.assert_allclose(sample, direct[:2])
            for j in range(2):
                np.testing.assert_allclose(tails[j], (1+(direct[2:]>=sample[j]-1e-10).sum(0))/40)
        immobile = s.histograms(runs[1:], 39, rng)
        _, ranks = s.evaluate(train, immobile, True)
        np.testing.assert_array_equal(ranks, np.ones((2,2)))

    def test_reproducible_panel_diagnostics(self):
        rows = toy()
        rows[0].name = n.OMIT
        panel = s.panel(rows, "recipe", 4, repeats=2, draws=39)
        self.assertEqual(panel, s.panel(rows, "recipe", 4, repeats=2, draws=39))
        self.assertEqual(panel["all"]["samples"], 18)
        self.assertEqual(panel["without_alignment_outlier"]["samples"], 6)
        self.assertEqual(panel["all"]["duration"]["test_orbit_below_4320"], 18)
        for f in n.FEATURES:
            self.assertEqual(panel["all"][f][s.METHODS[1]]["observed"]["positive025_test_immovable"], 0)


if __name__ == "__main__":
    unittest.main()
