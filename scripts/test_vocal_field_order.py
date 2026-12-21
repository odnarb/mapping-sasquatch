import unittest

import numpy as np

from vocal_field_order import features, locations, summary, greedy, HALF, SR


class OrderTests(unittest.TestCase):
    def test_invariance(self):
        y = np.random.default_rng(327).normal(size=(4, 2*HALF))
        a, b = features(y), features(-y*.2)
        for k in a:
            np.testing.assert_allclose(a[k], b[k], atol=1e-8)
        np.testing.assert_allclose(a["residual"].mean(1), 0, atol=1e-8)
        np.testing.assert_allclose(a["spectrum"].mean(2), 0, atol=1e-8)

    def test_edges_and_nonfinite(self):
        with self.assertRaises(ValueError):
            features(np.full((1,2*HALF), np.nan))
        with self.assertRaises(ValueError):
            locations({"a":np.zeros(SR)}, {"a":{"strict":{"centers":[.3]}}}, ["a"], "strict", False)

    def test_identical_ranks_all_ties(self):
        r = summary(np.zeros((577,1,1)), [("a",.4)], [("b",.6)])
        self.assertEqual(r["best_rank"], 576)
        self.assertEqual(r["median_nearest_rank"], 576)

    def test_disjoint_examples(self):
        labels = [("a",.5),("a",1.1),("a",1.3),("a",2.1)]
        anchors = [("b",.4),("b",1.1),("b",1.3),("c",1.3)]
        pairs = greedy(np.arange(16, dtype=float).reshape(4,4), labels, anchors)
        self.assertEqual([p["value"] for p in pairs], [0.,10.,15.])
