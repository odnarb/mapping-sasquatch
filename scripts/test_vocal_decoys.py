"""Synthetic stress-test checks, no field audio needed."""
import unittest
from unittest.mock import patch

import numpy as np

import vocal_decoys as d
import vocal_patterns as p


class DecoyTests(unittest.TestCase):
    def test_deterministic_independent_streams(self):
        for partials in d.FAMILIES.values():
            a = d.synth([1, 0], 3, partials)
            self.assertTrue(np.isfinite(a).all())
            np.testing.assert_array_equal(a, d.synth([1, 0], 3, partials))
            self.assertFalse(np.array_equal(a, d.synth([1, 1], 3, partials)))

    def test_same_score_as_original_search(self):
        with patch.object(d, "LEFT", 24), patch.object(d, "SEARCHES", {13: .5, 32: .6}):
            actual = d.maxima([13], (1, 2, 4))
            self.assertGreaterEqual(actual[32], actual[13])
            a = d.eligible([13, 0], 24, (1, 2, 4)).reshape(24, p.SIZE, -1)
            b = d.eligible([13, 1], 32, (1, 2, 4)).reshape(32, p.SIZE, -1)
            self.assertAlmostEqual(actual["first"], float((a[0]*b[0]).sum()), delta=.000011)
            for n in (13, 32):
                ref = p.compare((np.arange(24), a), (np.arange(n), b[:n]))
                self.assertAlmostEqual(actual[n], ref["original_max"], delta=.000011)

    def test_summary_includes_ties(self):
        row = d.summarize([.1, .3, .5, .7, .9], .7)
        self.assertEqual(row["met_or_exceeded"], 2)
        self.assertEqual(row["min_q1_median_q3_max"], [.1, .3, .5, .7, .9])
