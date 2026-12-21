"""Offline tests of phrase matching. No recordings needed."""
import unittest

import numpy as np

import vocal_absence as va


class AbsenceTests(unittest.TestCase):
    def test_three_groups_are_disjoint(self):
        ids = va.GALLERY + va.CALIBRATE + va.LATER
        self.assertEqual(sorted(ids), list(va.phrase.IDS))
        self.assertEqual(set(va.LATER), set(va.phrase.LABELS["hdn_audio"]))

    def test_calibration_is_inclusive(self):
        cutoff = va.threshold([4, 2, 1, 3, 9])
        self.assertEqual(cutoff, 4)
        self.assertTrue(va.classify([4], cutoff)["opening"])
        self.assertFalse(va.classify([4.01, 7], cutoff)["anywhere"])
        for invalid in ([1, 2], [1, 2, 3, 4, np.nan]):
            with self.assertRaises(ValueError):
                va.threshold(invalid)

    def test_late_requires_unique_hit_after_two_steps(self):
        self.assertFalse(va.classify([8, 6, 1], 4)["later"])
        self.assertTrue(va.classify([8, 6, 7, 1], 4)["later"])
        self.assertFalse(va.classify([8, 7, 6, 6], 4)["later"])
        self.assertIsNone(va.classify([1, 9, 1, 7], 4)["best_offset_s"])

    def test_mean_has_no_time_order(self):
        rng = np.random.default_rng(82)
        y = rng.normal(size=(3, 40, 24))
        inputs = {"spectrum": y}
        out = va.costs(inputs, {"spectrum": y[:, ::-1]}, "mean_spectrum")
        np.testing.assert_allclose(np.diag(out), 0., atol=1e-10)
        seq = va.costs(inputs, {"spectrum": y[:, ::-1]}, "spectrum")
        self.assertTrue(all(np.diag(seq) > 0))

    def test_copy_search_rejects_silence_and_detects_polarity(self):
        rng = np.random.default_rng(98)
        x = rng.normal(size=12800)
        y = np.r_[rng.normal(size=15000), rng.normal(size=18000)*1e-10]
        self.assertLess(va.max_corr(x, y), .2)
        self.assertEqual(va.max_corr(x, np.zeros_like(y)), 0)
        self.assertEqual(va.max_corr(x*0, y), 0)
        self.assertAlmostEqual(va.max_corr(x, np.r_[y, -.03*x+.02]), 1.)
        with self.assertRaises(ValueError):
            va.max_corr(y, x)

    def test_copy_against_brute_force(self):
        rng = np.random.default_rng(82)
        x = rng.normal(size=37)
        y = rng.normal(size=140)
        exact = max(abs(np.corrcoef(x, y[i:i+len(x)])[0, 1]) for i in range(len(y)-len(x)+1))
        self.assertAlmostEqual(va.max_corr(x, y), exact)


if __name__ == "__main__":
    unittest.main()
