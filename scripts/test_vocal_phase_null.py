"""Analytical invariants and CPU search checks for the phase sensitivity."""
import unittest
from unittest.mock import patch

import numpy as np

import vocal_phase_null as phase


class PhaseSensitivity(unittest.TestCase):
    def setUp(self):
        self.q = phase.normalize(np.random.default_rng(713).normal(size=(7, 40, 24)))
        self.z = phase.factors(123, 9)

    def test_normalization_and_factors(self):
        np.testing.assert_allclose((self.q**2).mean((1, 2)), 1)
        with self.assertRaises(ValueError):
            phase.normalize(np.zeros_like(self.q))
        self.assertEqual(self.z.shape, (10, 21))
        np.testing.assert_array_equal(self.z, phase.factors(123, 9))
        np.testing.assert_array_equal(self.z[0], 1)
        np.testing.assert_array_equal(self.z[:, 0], 1)
        np.testing.assert_array_equal(self.z[:, -1].imag, 0)
        np.testing.assert_allclose(abs(self.z), 1)

    def test_common_phase_preserves_cross_spectra_and_rms(self):
        x = phase.rotate(self.q, self.z, 0.)
        np.testing.assert_allclose(x[0], self.q, atol=1e-13)
        self.assertGreater(np.linalg.norm(x[1]-self.q), 1)
        np.testing.assert_allclose((x*x).mean((2, 3)), 1)
        f = np.fft.rfft(x, axis=2)
        cross = f[:, 1, :, 7]*f[:, 5, :, 19].conj()
        for i in range(1, len(x)):
            np.testing.assert_allclose(abs(f[i]), abs(f[0]), atol=1e-13)
            np.testing.assert_allclose(cross[i], cross[0], atol=1e-12)
            np.testing.assert_allclose(x[i].mean(1), self.q.mean(1), atol=1e-13)

    def test_fixed_track_trajectory_and_pooled_energy(self):
        groups = np.array(["a", "a", "b", "b", "a", "b", "c"])
        fixed = phase.template(self.q, groups)
        transformed = phase.rotate(self.q, self.z, fixed)
        for x in transformed:
            np.testing.assert_allclose(x.mean(1), self.q.mean(1), atol=1e-13)
            np.testing.assert_allclose(phase.template(x, groups), fixed, atol=1e-13)
            np.testing.assert_allclose(abs(np.fft.rfft(x-fixed, axis=1)),
                                       abs(np.fft.rfft(self.q-fixed, axis=1)), atol=1e-13)
            for group in np.unique(groups):
                np.testing.assert_allclose((x[groups == group]**2).sum(),
                                           (self.q[groups == group]**2).sum())
        self.assertFalse(np.allclose((transformed[1]**2).mean((1, 2)), 1))
        with self.assertRaises(ValueError):
            phase.template(self.q, groups[:-1])

    def test_score_repeats_full_search(self):
        q, a = self.q[:3], self.q[3:]
        fixed = q.mean(0)
        manual = np.stack([phase.reference(x, a) for x in phase.rotate(q, self.z, fixed)])
        with patch.object(phase, "distances", phase.reference):
            scores = phase.score(q, a, self.z, fixed, check=phase.reference(q, a))
        for k, stat in zip(phase.METRICS, [manual.min((1, 2)), np.median(manual.min(1), 1)]):
            self.assertAlmostEqual(scores[k]["actual"], stat[0])
            self.assertAlmostEqual(scores[k]["median"], np.median(stat[1:]))
            self.assertEqual(scores[k]["rank"], (stat <= stat[0]+1e-10).sum())
        self.assertEqual(phase.summarize(np.ones(2000))["rank"], 2000)

    def test_repacking(self):
        tracks = {"x": {"strict": {"centers": [.8, 1.07, 1.6], "packed": [.8, 1.6]}}}
        phase.check_packing(tracks)
        tracks["x"]["strict"]["packed"] = [1.07]
        with self.assertRaises(ValueError):
            phase.check_packing(tracks)

    def test_stress_check_boundaries(self):
        ranks = np.full((2, 3, 2, 2), 101)
        ranks[0, 0, 0, 0] = 100
        self.assertEqual(np.sum(phase.top_counts(ranks)), 1)
        ranks[1, 1, 1, 1] = 2001
        with self.assertRaises(ValueError):
            phase.top_counts(ranks)


if __name__ == "__main__":
    unittest.main()
