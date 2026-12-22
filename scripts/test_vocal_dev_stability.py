"""Check the direction of threshold transfer and rejection of stale locks."""
import unittest

import numpy as np

import vocal_dev_stability as audit


class Stability(unittest.TestCase):
    def test_transfer_orientation(self):
        base = np.tile(np.arange(50.), (6, 1))
        draws = np.stack([base, base+10, base-4])
        copy = draws.copy()
        rep = audit.sensitivity(draws, [2.]*6)
        self.assertAlmostEqual(rep["locked_initial"], .04)
        self.assertAlmostEqual(rep["frozen_fresh"], .06)
        self.assertEqual(rep["frozen_above_five"], 1)
        np.testing.assert_allclose(rep["frozen_fresh_by_draw"], [0, .12])
        self.assertAlmostEqual(rep["transfer_macro"][1][0], .24)
        np.testing.assert_array_equal(draws, copy)

    def test_folds_equal_reference_and_exclude_held_voice(self):
        d = np.random.default_rng(51).normal(size=(60, 60))
        z = audit.negative_scores(d)
        expected = audit.bench.calibrate(d)
        for key, scores in z.items():
            for held, x in enumerate(scores):
                self.assertEqual(audit.bench.cutoff(x), expected[held][key])
                varied = d.copy()
                i = slice(held*10, (held+1)*10)
                varied[i, :] = 0
                varied[:, i] = 0
                np.testing.assert_array_equal(audit.negative_scores(varied)[key][held], x)

    def test_stale_and_tied_scores(self):
        scores = np.zeros((2, 6, 450))
        with self.assertRaises(ValueError):
            audit.sensitivity(scores, [1.]*6)
        with self.assertRaises(ValueError):
            audit.sensitivity(scores[:1], [0.]*6)
        self.assertEqual(audit.sensitivity(scores, [0.]*6)["frozen_fresh"], 0.)


if __name__ == "__main__":
    unittest.main()
