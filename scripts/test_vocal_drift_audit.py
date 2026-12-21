"""Offline tests for the motion-aware echo study."""
import json
import unittest

import numpy as np

import vocal_drift_audit as vd

va = vd.va


class MotionTest(unittest.TestCase):
    def test_symmetric_grid_and_stationary_baseline(self):
        self.assertEqual(len(vd.RATES), 29)
        self.assertEqual(set(vd.RATES), set(range(-56, 57, 4)))
        y = np.random.default_rng(10).normal(size=vd.N)
        stationary, motion = vd.search(y)
        self.assertLessEqual(abs(stationary.score), abs(motion.score))
        lag, score = va.lags(y)[vd.vt.RULE["index"]]
        self.assertAlmostEqual(score, stationary.score, places=12)
        self.assertEqual(lag, stationary.lag)
        self.assertEqual(0, stationary.drift)

    def test_fixed_and_drifting_reflections(self):
        y = np.random.default_rng(4).normal(size=vd.N)
        for drift, gain in ((0, .56), (28, -.75), (-16, .62), (41.9, .45)):
            lag = 4017
            z = va.reflect(y, lag, gain, drift=drift)
            stationary, fit = vd.search(z)
            self.assertTrue(vd.localize(fit, (lag, drift, 0.))[2])
            self.assertEqual(np.sign(fit.score), np.sign(gain))
            self.assertLess(abs(fit.drift-drift), 4)
            if not drift:
                self.assertEqual(stationary, fit)
                np.testing.assert_array_equal(vd.cancel(z, fit), va.inverse(z, lag))

    def test_motion_inverse_and_input_guards(self):
        rng = np.random.default_rng(101)
        y = rng.normal(size=vd.N)
        for d in (-24, 20):
            z = va.reflect(y, 4096, .55, drift=d)
            residual = vd.cancel(z, vd.Peak(4096, d, .2))
            self.assertLess(np.linalg.norm(residual-y), .50*np.linalg.norm(z-y))
        with self.assertRaises(ValueError):
            vd.cancel(y, vd.Peak(0, -40, .3))
        with self.assertRaises(ValueError):
            vd.search(y[1:])
        with self.assertRaises(ValueError):
            vd.search(np.zeros(vd.N))

    def test_midpoint_and_path_are_distinct(self):
        peak = vd.Peak(2000, 0, 1.)
        self.assertEqual(vd.localize(peak, (1980, 40, 0)), (False, True, False))
        self.assertEqual(vd.localize(peak, (2000, 0, -22)), (True, False, False))
        self.assertEqual(vd.localize(peak, None), (False, False, False))

    def test_development_and_holdout_cases(self):
        self.assertFalse(set(vd.DEV).intersection(va.DEV))
        self.assertLess(va.HOLDOUT+4096, vd.HOLDOUT)
        self.assertLess(max(vd.DEV), va.HOLDOUT)
        shapes = list(va.profiles(False).values())
        a = list(vd.cases(1191, shapes))
        b = list(vd.cases(1191, shapes))
        self.assertTrue(vd.TUNE.issubset({v[0] for v in a}))
        self.assertEqual(len(a), 17)
        for (k, y, ref, actual), (other, z, alt, delay) in zip(a, b):
            self.assertEqual(k, other)
            self.assertEqual(actual, delay)
            self.assertEqual(k.startswith("dual"), ref is not None)
            self.assertEqual("echo" in k or "motion" in k, actual is not None)
            np.testing.assert_array_equal(y, z)
            np.testing.assert_array_equal(ref, alt)

    def test_lag_calibration_counts_localization_errors(self):
        rows = [(.1, False, False), (.2, False, False),
                (.6, True, False), (.7, True, True)]
        result = vd.calibrate(rows)
        self.assertEqual(result["threshold"], .7)
        self.assertEqual(result["dev_balanced"], .75)
        self.assertEqual(result["specificity"], 1.)

    def test_same_frozen_outcomes(self):
        shapes = list(va.profiles(False).values())
        case = next(x for x in vd.cases(61123, shapes) if x[0] == "dual_echo")
        _, y, truth, actual = case
        rules = {key: vd.vt.RULE for key in vd.METHODS}
        old = va.trial(y, truth, actual[0], vd.vt.RULE)
        new = vd.score(y, truth, actual, rules)
        self.assertEqual(new[:4], (old[2], old[4], old[0], old[1]))
        self.assertEqual(new[6:8], old[5:])
        self.assertEqual(new[2:8], new[8:14])

    def test_paired_changes_and_dependent_controls(self):
        a = np.array([0, 0, 0, 1])
        b = np.array([0, 1, 1, 0])
        changes = vd.paired(a, b)
        self.assertEqual((changes["gained"], changes["lost"]), (2, 1))
        self.assertEqual(changes["difference"], .25)
        self.assertLess(changes["ci"][0], .25)
        self.assertGreater(changes["ci"][1], .25)
        data = dict(example=[[1, 1]+[1, 1, 1, 1, 0, 1]*3])
        report = vd.summarize(data)
        control = vd.summarize(data, independent=False)
        self.assertIn("motion_minus_stationary", report["example"])
        self.assertNotIn("motion_minus_stationary", control["example"])
        self.assertNotIn("raw_ci", control["example"])
        json.dumps(report, allow_nan=False)
        with self.assertRaises(ValueError):
            vd.summarize(dict(bad=[[0, 0]+[1, 1, 1, 1, 0, 1]*3]))


if __name__ == "__main__":
    unittest.main()
