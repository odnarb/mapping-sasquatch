import unittest

import numpy as np
import vocal_channel_transfer as ct


class ChannelTests(unittest.TestCase):
    def setUp(self):
        self.rng = np.random.default_rng(611)
        self.x = self.rng.normal(size=8*ct.STEP+123)

    def score(self, y, fold="alternating"):
        return ct.coherence_stats(np.stack([self.x, y], axis=1))[fold]["80-4800"]

    def test_filtered_copy(self):
        y = .6*np.roll(self.x, 3) + .15*np.roll(self.x, 8)
        score = self.score(y)
        for d in score.values():
            self.assertGreater(d["energy_gain"], .995)

    def test_polarity(self):
        for d in self.score(-2*self.x).values():
            self.assertGreater(d["energy_gain"], .999)

    def test_silence(self):
        score = self.score(0*self.x)
        self.assertIsNone(score["L_to_R"])
        self.assertAlmostEqual(score["R_to_L"]["energy_gain"], 0)

    def test_independent(self):
        for d in self.score(self.rng.normal(size=self.x.shape)).values():
            self.assertLess(abs(d["energy_gain"]), .07)

    def test_same_fit_but_wrong_later_block(self):
        y = self.x.copy()
        y[4*ct.STEP:] *= -1
        for d in self.score(y, "halves").values():
            self.assertLess(d["energy_gain"], -2.8)

    def test_fold_exclusion(self):
        x = np.stack([self.x, .8*self.x], axis=1)
        train = ct.masked_average(ct.blocks(x), np.arange(8)%2)
        x[:ct.STEP] = 0
        changed = ct.masked_average(ct.blocks(x), np.arange(8)%2)
        np.testing.assert_array_equal(train[0], changed[0])
        self.assertFalse(np.allclose(train[1], changed[1]))
        a = ct.coherence_stats(x, [2.1, 2.5])
        self.assertEqual(a["alternating"]["queue_intersecting_seconds"]["L_to_R"]["seconds"], 2)
        self.assertEqual(a["full_seconds"], 8)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            ct.blocks(self.x)
        with self.assertRaises(ValueError):
            ct.blocks(np.zeros((ct.STEP, 2)))
        with self.assertRaises(ValueError):
            ct.masked_average(np.ones((3,5,7)), np.zeros(3))
