"""Cosine decomposition and pair diagnostics on synthetic matrices."""
import unittest

import numpy as np

import vocal_residual_modes as m


class Modes(unittest.TestCase):
    def test_orthogonal_projection(self):
        x = np.random.default_rng(79).normal(size=(3, 40, 24))
        for axis in (1, 2):
            a = m.smooth(x, axis, 4)
            np.testing.assert_allclose(m.smooth(a, axis, 4), a, atol=1e-12)
            self.assertAlmostEqual(float(np.sum((x-a)*a)), 0., places=10)
            np.testing.assert_allclose(a.mean(axis), 0., atol=1e-12)
            with self.assertRaises(ValueError):
                m.smooth(x, axis, x.shape[axis])

    def test_smooth_temporal_mode(self):
        base = np.cos(np.pi*(np.arange(40)+.5)/40)
        x = base[None,:,None] * np.array([2., 1., -1.])
        np.testing.assert_allclose(m.smooth(x, 1, 1), x, atol=1e-12)
        with self.assertRaises(ValueError):
            m.smooth(x, 0, 1)

    def test_repeat_has_rank_one_after_projection(self):
        a, b, c = np.random.default_rng(829).normal(size=(3, 40, 24))
        result = m.audit(np.stack([a,b]), np.stack([b*2,c]), [1,2], [3,4], counts=(1,))
        self.assertEqual(result["scaled_winner"], [2,3])
        self.assertEqual(result["pair_count"], 4)
        self.assertEqual(result["direct"]["rank"], 1)
        for r in result["tests"]:
            self.assertEqual(r["projected"]["rank"], 1)
            self.assertEqual(r["remainder"]["rank"], 1)
            self.assertTrue(all(0 < p < 1 for p in r["winner_power_fraction"]))


if __name__ == "__main__":
    unittest.main()
