"""Synthetic controls for circular and full-search phase surrogates."""
import unittest

import numpy as np

import vocal_native_controls as c


class NativeControls(unittest.TestCase):
    def test_stereo_power_and_cross_spectrum_preserved(self):
        a = np.random.default_rng(3).normal(size=(c.N+901, 2))
        b = c.rotated(a, np.random.default_rng(5))
        self.assertFalse(np.allclose(a, b))
        self.assertTrue(np.array_equal(b, c.rotated(a, np.random.default_rng(5))))
        for start in (0, c.N):
            x, y = (np.fft.rfft(t[start:start+c.N], axis=0) for t in (a, b))
            np.testing.assert_allclose(abs(x), abs(y), atol=1e-9)
            np.testing.assert_allclose(x[:, 0]*x[:, 1].conj(), y[:, 0]*y[:, 1].conj(),
                                       atol=1e-8)

    def test_single_tone_can_defeat_circular_control(self):
        # For one Fourier line, changing the phase is nearly a time shift.
        t = np.arange(c.N)*2*np.pi*60/c.N
        a = np.stack([np.cos(t), np.sin(t)], axis=1)
        rng = np.random.default_rng(8)
        self.assertEqual(c.circular_passes(a, a, rng), c.DRAWS)
        self.assertEqual(c.circular_passes(a, a*0, rng), 0)

    def test_broadband_and_shapes(self):
        rng = np.random.default_rng(4)
        a = rng.normal(size=(c.N, 2))
        self.assertEqual(c.circular_passes(a, a, rng), 0)
        with self.assertRaises(ValueError):
            c.circular_passes(a[:-1], a, rng)

    def test_neighbor_and_reference_shift_distinguished(self):
        rng = np.random.default_rng(334)
        x = rng.normal(size=(4*c.SR, 2))
        hit = dict(center_s=2., lag_samples=0, polarity=-1)
        audit = c.fixed_controls(x, -x, [hit])
        self.assertEqual(audit["neighbors_both_above_90"], 2)
        self.assertEqual(audit["shifted"], 2)
        self.assertLess(audit["max_shifted_abs_r"], .1)
        self.assertEqual(audit["circular_passes"], 0)
        self.assertIsNone(c.fixed_controls(x, -x, [])["max_shifted_abs_r"])


if __name__ == "__main__":
    unittest.main()
