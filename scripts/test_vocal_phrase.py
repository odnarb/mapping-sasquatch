"""Position-control QA. No story recordings required."""
import unittest

import numpy as np

import vocal_phrase as p


class PhraseControl(unittest.TestCase):
    def test_silence_and_relative_gain(self):
        rng = np.random.default_rng(63)
        y = np.r_[np.zeros(3*p.FRAME), rng.normal(size=p.SR), np.zeros(p.SR)]
        starts, signal = p.features(y)
        quiet_starts, quiet = p.features(.2*y)
        np.testing.assert_array_equal(starts, [3, 8, 13])
        np.testing.assert_array_equal(starts, quiet_starts)
        for key in signal:
            np.testing.assert_allclose(signal[key], quiet[key], atol=1e-7)
        with self.assertRaises(ValueError):
            p.features(y*0)
        with self.assertRaises(ValueError):
            p.features(y[:p.FRAME*25])

    def test_warp_and_endpoints(self):
        a = np.zeros((1, p.WIDTH, 1))
        a[0, 15:] = 1
        b = np.roll(a, 4, axis=1)
        b[:, :4] = 0
        self.assertEqual(p.distances(a,b)[0,0], 0)
        b[:, -1] = 0
        self.assertGreater(p.distances(a,b)[0,0], 0)
        np.testing.assert_allclose(p.distances(a,b), p.distances(b,a).T)
        self.assertEqual(p.distances(a,a+10).shape, (1,1))
        flat = a*0
        self.assertEqual(p.distances(flat, flat+2)[0,0], 4)

    def test_probe_and_later_cannot_leak_into_anchors(self):
        later = p.LABELS["hdn_audio"]
        onset = dict.fromkeys(p.IDS, 5)
        costs = {}
        for i in p.IDS:
            d = np.ones((6, len(p.IDS)))
            d[4 if i in later else 0] = 0
            for j, k in enumerate(p.IDS):
                if i == k or k in later:
                    d[:, j] = np.nan
            costs[i] = d
        result = p.evaluate(costs, onset, later)
        self.assertEqual(result["opening_rank"]["wins"], 50)
        self.assertEqual((result["initial_hits"], result["later_hits"]), (10, 5))
        self.assertEqual([r["n_anchors"] for r in result["clips"]],
                         [10 if i in later else 9 for i in p.IDS])
        self.assertIsNone(p.ranks([]))
        self.assertEqual(p.ranks([2,0,-2])["concordance"], .5)

    def test_no_negative_class_and_ambiguous_starts(self):
        onset = dict.fromkeys(p.IDS, 5)
        tied = {i: np.ones((6, len(p.IDS))) for i in p.IDS}
        result = p.evaluate(tied, onset, (), (10, 11))
        self.assertEqual(result["unavailable"], 13)
        self.assertIsNone(result["opening_rank"])
        self.assertTrue(all(r["n_anchors"] == 12 for r in result["clips"]))

    def test_shifted_copy_screen_with_polarity_flip(self):
        rng = np.random.default_rng(443)
        y = {i: rng.normal(size=p.SR) for i in p.IDS}
        y[7] = -np.roll(y[4], 539)
        out = p.repeat_screen(y, dict.fromkeys(p.IDS, 2))
        self.assertEqual(out["pairs_above_095"], [[4,7]])
        self.assertEqual(out["lag_samples"], 539)
        self.assertEqual(out["max_abs_r_400ms"], 1.)


if __name__ == "__main__":
    unittest.main()
