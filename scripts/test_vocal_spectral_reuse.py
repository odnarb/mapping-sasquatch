import unittest

import numpy as np

from vocal_spectral_reuse import bands, signatures, warp, build, screen, compare, FRAMES, LENGTH, SR


class TestSpectralReuse(unittest.TestCase):
    def setUp(self):
        self.rng = np.random.default_rng(92177)
        self.wave = self.rng.normal(0, .05, LENGTH)
        self.key = dict(source="a", center=.4, check=None, expected=None)

    def test_rate_unity_and_level(self):
        self.assertTrue(np.array_equal(self.wave, warp(self.wave, 1)))
        self.assertEqual(bands(self.wave).shape, (FRAMES, 12))
        np.testing.assert_allclose(bands(self.wave), bands(-self.wave*.2), atol=1e-9)

    def test_static_bands_removed(self):
        x = self.rng.normal(size=(4, 17, 4))
        bias = self.rng.normal(size=(4, 1, 4))
        np.testing.assert_allclose(signatures(x+bias), signatures(x), atol=1e-10)
        self.assertFalse(signatures(np.zeros_like(x)).any())

    def test_tile_and_file_boundaries(self):
        y = self.rng.normal(size=(54, 3))
        q = np.stack([y[:11], y[17:28], y[-11:]])
        scores, indices = compare(q, y, [np.inf]*3, chunk=17)
        np.testing.assert_allclose(scores, 1, atol=1e-6)
        np.testing.assert_array_equal(indices, [0, 17, 43])

    def test_block_self_and_allow_distant_hit(self):
        keys, bank = build([(self.key, self.wave, None)])
        self.assertEqual(screen(self.wave, keys, bank, "a"), [])
        y = np.r_[self.wave, np.zeros(SR//5), -warp(self.wave, .99)]
        r = screen(y, keys, bank, "a")
        self.assertEqual(len(r), 1)
        self.assertEqual(r[0]["reference_center"], 1.4)
        self.assertEqual(r[0]["rate"], .99)
        self.assertAlmostEqual(r[0]["r"], 1, places=5)

    def test_reject_nonfinite_waveform(self):
        self.wave[4] = np.nan
        with self.assertRaises(ValueError):
            bands(self.wave)
