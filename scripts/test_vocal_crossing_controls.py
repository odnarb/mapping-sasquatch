"""Synthetic checks for counterbalanced moving-pitch experiments."""
import json
import unittest

import numpy as np

import vocal_crossing_controls as cc


class Crossing(unittest.TestCase):
    def test_marginal_waveforms_and_order_geometry(self):
        for mode, assign in cc.PAIRS.items():
            self.assertEqual(sorted(k for pair in assign for k in pair), list(range(4)))
            for duration in cc.DURATIONS:
                signals, noise = cc.sources(1181, duration)
                self.assertAlmostEqual(np.sqrt(np.mean(noise*noise)), 10**(-24/20))
                for i, j in assign:
                    p, q = signals[i][1], signals[j][1]
                    reversal = (p[-1]-q[-1])*(p[0]-q[0]) < 0
                    self.assertEqual(reversal, mode == "crossing")
                    if mode == "separated":
                        self.assertGreater(np.min(np.maximum(p, q)/np.minimum(p, q)), 1.12)

    def test_exact_counterexample(self):
        x = cc.nonidentifiable()
        self.assertEqual(x["max_sum_difference"], 0.)
        self.assertGreater(x["max_component_change"], .5)
        self.assertEqual(x["midpoint_hz"], [190., 190.])

    def test_rank_and_slope_on_known_glides(self):
        duration = .72
        signals, _ = cc.sources(3113, duration)
        for mode, assignments in cc.PAIRS.items():
            for i, j in assignments:
                a, p = signals[i]
                b, q = signals[j]
                truth = np.column_stack((p, q))
                est = np.sort(truth, axis=1)
                hit = np.ones(len(p), dtype=bool)
                result = cc.identity(a+b, est, truth, hit, duration)
                self.assertEqual(result["scored"], 1)
                self.assertEqual(result["rank_wrong"], int(mode == "crossing"))
                self.assertEqual(result["slope_wrong"], 0)
                withheld = cc.identity(a+b, est, truth, ~hit, duration)
                self.assertEqual(withheld["history"], 1)
                self.assertEqual(withheld["scored"], 0)
                self.assertEqual(withheld["rank_correct"], 0)
                self.assertEqual(withheld["slope_correct"], 0)
                self.assertEqual(withheld["timbre_correct"], 0)

    def test_missing_endpoint_not_a_correct_or_wrong_link(self):
        duration = cc.DURATIONS[0]
        y = np.zeros(cc.va.N)
        truth = np.full((len(cc.CENTER), 2), 110.)
        track = np.zeros_like(truth)
        result = cc.identity(y, track, truth, np.ones(len(track), dtype=bool), duration)
        self.assertFalse(any(result.values()))

    def test_paired_seed_summary(self):
        result = cc.trial((771, .72))[-1]
        report = cc.summary([result]*3, np.random.default_rng(7))
        self.assertEqual(report["counts"]["crossing"]["n"], 6)
        self.assertEqual(report["counts"]["separated"]["n"], 6)
        self.assertEqual(report["counts"]["single"]["n"], 12)
        for row in report["crossing_minus_separated"].values():
            self.assertEqual(row["interval"], [row["value"]]*2)
        json.dumps(report, allow_nan=False)


if __name__ == "__main__":
    unittest.main()
