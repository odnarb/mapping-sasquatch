"""Locked paths, independent range preprocessing and additive cost tests."""
import unittest

import numpy as np

import vocal_path_transfer as paths


class PathTransfer(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(1392)
        self.q = rng.normal(size=(3, 40, 24))
        self.a = rng.normal(size=(5, 40, 24))

    def test_reconstructed_paths_obey_steps_and_weights(self):
        d, trace = paths.align(self.q, self.a)
        for k in range(len(d)):
            result = paths.attribution(self.q, self.a, k, trace)
            positions = np.array(result["path"])
            np.testing.assert_array_equal(positions[0], [0, 0, 2])
            np.testing.assert_array_equal(positions[-1, :2], [39, 39])
            self.assertLessEqual(np.max(abs(positions[:, 0]-positions[:, 1])), 8)
            delta = np.diff(positions[:, :2], axis=0)
            self.assertTrue(((delta >= 0) & (delta <= 1)).all())
            np.testing.assert_array_equal(delta.sum(1), positions[1:, 2])
            self.assertAlmostEqual(sum(result["by_band"].values()), d[k])
            self.assertAlmostEqual(sum(v["cost"] for v in result["centers"].values()), d[k])
            self.assertAlmostEqual(sum(v["weight"] for v in result["centers"].values()), 1.)
            self.assertLessEqual(result["slope_component"], d[k]+1e-10)

    def test_diagonal_identity_and_ties(self):
        q = np.zeros((2, 40, 1))
        values, (_, _, w) = paths.align(q, q)
        np.testing.assert_array_equal(values, 0)
        np.testing.assert_array_equal(w[:, :40], 2)
        np.testing.assert_array_equal(w[:, 40:], 0)

    def test_no_shared_floors_or_raw_bins(self):
        power = np.exp(self.q)
        bands = paths.RANGES
        weights = paths.mel_filters()
        self.assertFalse((weights[bands["low"]].sum(0)*weights[bands["high"]].sum(0)).any())
        for name, omitted in (("low", slice(10, None)), ("high", slice(None, 14))):
            altered = power.copy()
            altered[:, :, omitted] *= 1e18
            for detrend in (True, False):
                original = paths.bands(power, name, detrend)
                np.testing.assert_array_equal(original, paths.bands(altered, name, detrend))
                np.testing.assert_allclose(original.mean(2), 0, atol=1e-13)
                np.testing.assert_allclose(original.mean(1), 0, atol=1e-13)
        with self.assertRaises(ValueError):
            paths.bands(power, "guard", False)

    def test_locked_evaluation_never_beats_free_optimum(self):
        _, locked = paths.align(self.q[:, :, :10], self.a[:, :, :10])
        q, a = self.q[:, :, 14:], self.a[:, :, 14:]
        costs = paths.evaluate(paths.local(q, a), locked)
        best = paths.phase.reference(q, a).ravel()
        self.assertTrue(np.all(costs >= best-1e-10))
        self.assertGreater(np.mean(costs-best), .01)

    def test_planted_copy_identifiable_across_bands(self):
        rng = np.random.default_rng(17)
        q = rng.normal(size=(3, 2*paths.HALF))
        a = rng.normal(size=(4, 2*paths.HALF))
        a[2] = q[1]
        result = paths.compare(q, a, full=True)
        for row in result["checks"]:
            self.assertEqual((row["query"], row["anchor"]), (1, 2))
            self.assertEqual(row["held"]["rank"], 1)
            self.assertAlmostEqual(row["held"]["original"], 0)
        self.assertAlmostEqual(result["trace"]["winner"]["total"], 0)


if __name__ == "__main__":
    unittest.main()
