import unittest

import numpy as np

from vocal_reuse_tracks import lines, best_corr, check, describe, SR


def trajectory():
    return [dict(center=i/10, reference_center=2+i*.099, r=.83) for i in range(4, 42)]


class PathTest(unittest.TestCase):
    def test_speed_and_gap(self):
        hits = trajectory()
        for i in (6, 7, 15, 16, 17):
            hits[i]["r"] = .6
        runs = list(lines(hits))
        self.assertEqual(len(runs), 2)
        self.assertAlmostEqual(runs[0]["rate"], .99)
        self.assertAlmostEqual(runs[1]["offset_s"], 2)

    def test_reject_isolated_and_jumps(self):
        hits = trajectory()[:8]
        hits[3]["reference_center"] += 1
        self.assertEqual(list(lines(hits)), [])

    def test_silence_and_polarity(self):
        y = np.random.default_rng(123).normal(size=5000)
        self.assertEqual(best_corr(np.zeros(500), y)[0], 0)
        v, i = best_corr(y[502:1002], .9-y*.35)
        self.assertAlmostEqual(v, -1)
        self.assertEqual(i, 502)

    def test_rate_warp_recovered(self):
        x = np.random.default_rng(1128).normal(size=SR*5)
        y = np.zeros(10*SR)
        target = np.arange(round(len(x)*.99))
        y[2*SR+target] = -.2*np.interp(target/.99, np.arange(len(x)), x)
        fit = list(lines(trajectory()))[0]
        outcome = describe(check(x,y,fit))
        self.assertTrue(outcome["supported"])
        self.assertGreater(outcome["median_abs"], .7)
        self.assertLess(outcome["off_median_abs"], .22)
        self.assertFalse(describe(check(x, y[::-1], fit))["supported"])

    def test_no_support_without_off_target_checks(self):
        self.assertFalse(describe([dict(raw_r=.99, shifts={})]*30)["supported"])
