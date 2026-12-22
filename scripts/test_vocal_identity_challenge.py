"""Tests for balanced glide-identity challenges."""
import json
import unittest

import numpy as np

import vocal_identity_challenge as vi


class IdentityChallenge(unittest.TestCase):
    def test_identical_prefix_and_reversed_assignment(self):
        prefix = vi.cc.T < 0
        left = vi.cc.T[vi.cc.CENTER] < 0
        for mode, a, b, y, z in vi.scenarios(151, .72):
            np.testing.assert_array_equal(a[prefix], b[prefix])
            np.testing.assert_array_equal(y[left], z[left])
            np.testing.assert_array_equal(y[~left], z[~left, ::-1])
            np.testing.assert_array_equal(np.sort(y, axis=1), np.sort(z, axis=1))
            self.assertEqual(np.array_equal(a, b), mode == "identical")

    def test_phase_origin_and_seed_reproducibility(self):
        f = np.full(vi.va.N, 200.)
        p = vi.phase(f)
        self.assertEqual(p[len(p)//2], 0.)
        np.testing.assert_allclose(np.diff(p), 2*np.pi*200/vi.va.SR, rtol=1.e-10)
        x = list(vi.scenarios(2033, .36))
        y = list(vi.scenarios(2033, .36))
        self.assertEqual(len(x), 4)
        for first, second in zip(x, y):
            for a, b in zip(first[1:], second[1:]):
                np.testing.assert_array_equal(a, b)

    def test_identical_sample_chance_rate(self):
        rows = [vi.trial((s, .72))[2] for s in (145, 182, 776)]
        summary = vi.summarize(rows, np.random.default_rng(10))
        equal = summary["identical"]
        self.assertEqual(equal["same_sum"], 3)
        self.assertGreater(equal["common_scored"], 0)
        for key in vi.METHODS:
            self.assertEqual(equal[key]["balanced"], .5)
            self.assertEqual(equal[key]["interval"], [.5, .5])
        for result in summary.values():
            self.assertLessEqual(result["common_scored"], result["pairs"])
            if result["common_scored"]:
                self.assertEqual(result["rank"]["balanced"], .5)
        json.dumps(summary, allow_nan=False)


if __name__ == "__main__":
    unittest.main()
