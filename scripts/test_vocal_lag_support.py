"""Offline tests for descriptive lag support and supplemental exclusions."""
import unittest

import numpy as np

import vocal_lag_support as ls


class LagSupport(unittest.TestCase):
    def test_mask_variants(self):
        layers = {k: [] for k in ls.ri.LAYERS}
        index = dict(hashes=dict(test="sha"), tracks=dict(test=dict(spans=layers)))
        layers["dense"] = [(0., .4)]
        layers["weak"] = [(3.29, 3.7)]
        result = ls.masks("test", "sha", index, 0)
        self.assertEqual(result, dict(base=True, fixed=True, native=False,
                                      strict=False, sensitivity=False))
        self.assertEqual(ls.masks("test", "sha", index, ls.N),
                         dict(base=True, fixed=True, native=True, strict=True, sensitivity=False))
        with self.assertRaises(ValueError):
            ls.masks("test", "bad", index, 0)

    def test_broadband_copy_offsets_and_channels(self):
        y = np.random.default_rng(12).normal(size=3*ls.N)
        z = ls.va.reflect(y, 4200, -.8)
        chosen = ls.peak(z[ls.N:2*ls.N])
        self.assertTrue(chosen["alarm"])
        self.assertEqual(chosen["lag"], 4200)
        result = ls.inspect(z, ls.N, chosen, z)
        self.assertEqual(result["agreeing_bands"], 5)
        self.assertEqual(len(result["offsets"]), 5)
        self.assertEqual(result["offsets"], result["other_offsets"])
        self.assertTrue(all(r["agrees"] for r in result["offsets"]))
        self.assertAlmostEqual(result["channel_r"], 1.)
        self.assertTrue(0 < result["concentration"] < .25)
        self.assertEqual(len(ls.offsets(z, 0, chosen)), 3)

    def test_repeated_pulses_can_mark_without_echo(self):
        out = ls.repeated_pulses(6)
        self.assertEqual(out["exact"]["n"], 6)
        self.assertEqual(sum(out["exact"]["band_counts"]), 6)
        self.assertGreater(out["exact"]["band_counts"][-1], 0)
        self.assertEqual(ls.collect([]), {"n": 0})

    def test_agreement_requires_both_sign_and_tolerance(self):
        chosen = dict(lag=2000, score=-.2)
        self.assertTrue(ls.matches(chosen, dict(lag=2016, score=-.1)))
        self.assertFalse(ls.matches(chosen, dict(lag=2017, score=-.1)))
        self.assertFalse(ls.matches(chosen, dict(lag=2000, score=.1)))


if __name__ == "__main__":
    unittest.main()
