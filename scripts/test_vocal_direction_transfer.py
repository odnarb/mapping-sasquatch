"""Synthetic checks for a fully frozen reversal contrast."""
import unittest
from unittest.mock import patch

import numpy as np

import vocal_direction_transfer as direction


class DirectionTransfer(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(468)
        self.q = rng.normal(size=(5, 40, 3))
        self.a = rng.normal(size=(9, 40, 3))
        self.use = np.array([[0, 2, 4, 5, 6], [1, 2, 4, 7, 8]])

    def test_reversal_is_antisymmetric_and_repeats_search(self):
        s, med = direction.scores(self.q, self.a, self.use)
        r, other = direction.scores(self.q, self.a[:, ::-1], self.use)
        np.testing.assert_allclose(s[:, 1], -r[:, 1], atol=1e-13)
        np.testing.assert_allclose(s[:, 0]-r[:, 0], s[:, 1], atol=1e-13)
        np.testing.assert_array_equal(med[::-1], other)
        for i, ids in enumerate(self.use):
            d = direction.phase.reference(self.q, self.a[ids])
            np.testing.assert_allclose(s[i, 0], direction.power.statistics(d[None])[0])

    def test_calibration_ranks_ties_and_thresholds(self):
        cal = np.arange(999).reshape(999, 1, 1)
        x = np.array([-1, 0, 1, 998, 999]).reshape(5, 1, 1)
        np.testing.assert_array_equal(direction.rank(cal, x).ravel(), [1, 2, 3, 1000, 1000])
        self.assertEqual(direction.TOP, 50)
        self.assertEqual(direction.STRICT, int(.05*1000/16))
        self.assertGreater(direction.FIRST, direction.power.TRIALS)

    def test_transfer_gate_requires_contrast_and_both_controls(self):
        ranks = np.full((10, 37, 2, 4), 51)

        def passes():
            return direction.qualified([dict(primary=direction.summary(ranks, 50))])

        ranks[:8, 1, 0, 0] = 1  # Distance alone cannot pass the gate.
        self.assertFalse(passes())
        ranks[:8, 1, 1, 0] = 1
        self.assertTrue(passes())
        ranks[:2, 4, 1, 0] = 1  # Same energy, wrong direction.
        self.assertFalse(passes())
        ranks[:, 4, 1, 0] = 51
        ranks[:2, 0, 1, 0] = 1  # Independent nuisance scenes.
        self.assertFalse(passes())

    def test_no_leakage_across_simulated_sets(self):
        seen = []
        actual = direction.power.scene

        def get_scene(shape, index):
            seen.append(index)
            return actual(shape, index)

        with patch.object(direction, "CALIBRATION", 2), patch.object(direction.power, "TRIALS", 2), \
             patch.object(direction.power, "scene", side_effect=get_scene):
            calibration, drift = direction.calibrate((16, 36))
            result = direction.validation((16, 36), calibration)
            self.assertEqual(result.shape, (2, 37, 2, 4))
            self.assertEqual(seen, [direction.FIRST, direction.FIRST+1, 0, 1])
            frozen = dict(calibration=calibration, pooled_medians=drift, shape=[16, 36])
            with self.assertRaises(ValueError):
                direction.benchmark(self.q, self.a, frozen)

    def test_pooled_drift_diagnostic_is_separate(self):
        frozen = dict(calibration=np.full((999, 2, 4), -1e6), pooled_medians=np.zeros((999, 2)),
                      shape=[len(self.q), len(self.a)])
        result = direction.benchmark(self.q, self.a, frozen)
        self.assertEqual(len(result["measures"]), 8)
        for row in result["measures"]:
            self.assertEqual(row["rank"], 1000)
        self.assertTrue(min(result["pooled_original_reversed"]) > 0)


if __name__ == "__main__":
    unittest.main()
