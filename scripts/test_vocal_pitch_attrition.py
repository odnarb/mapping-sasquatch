"""Synthetic tests. No natural recordings required."""
import json
import unittest

import numpy as np

import vocal_pitch_attrition as pa

dp = pa.dp


class Attrition(unittest.TestCase):
    def test_moving_threshold_matches_preexisting_detector(self):
        rng = np.random.default_rng(111)
        for _ in range(100):
            t = np.arange(79)/79
            lo = 150+20*np.sin(11*t+rng.uniform(0, 6))
            hi = 280+40*np.sin(9*t+rng.uniform(0, 6))
            x = np.column_stack([lo, hi, np.ones(79)])
            x[rng.uniform(size=79) < .25] = 0
            result = pa.stages(x, None, 8)
            self.assertEqual(result["raw"], bool(dp.runs(x)))
            self.assertFalse(result["supported"])
            self.assertEqual(sorted(result.values(), reverse=True), list(result.values()))

    def test_duration_and_agreement_are_separate(self):
        x = np.column_stack([np.linspace(120, 128, 6), np.linspace(220, 206, 6), np.ones(6)])
        agreement = np.array([1, 1, 1, 1, 0, 0], dtype=bool)
        self.assertFalse(pa.stages(x, agreement, 8)["enough"])
        short = pa.stages(x, agreement, 6)
        self.assertTrue(short["raw"])
        self.assertFalse(short["supported"])
        agreement[4] = True
        self.assertTrue(pa.stages(x, agreement, 6)["supported"])

    def test_gap_and_jump_before_motion(self):
        x = np.tile([100., 200., 1.], (9, 1))
        x[4] = 0
        a = pa.stages(x, None, 8)
        self.assertTrue(a["enough"])
        self.assertFalse(a["consecutive"])
        x[4] = [119., 230., 1.]
        b = pa.stages(x, None, 8)
        self.assertTrue(b["consecutive"])
        self.assertFalse(b["smooth"])
        x[4] = x[0]
        c = pa.stages(x, None, 8)
        self.assertTrue(c["smooth"])
        self.assertFalse(c["moving"])

    def test_crossing_requires_continuous_source_pitches(self):
        a = np.column_stack([np.zeros(15), np.ones(15), np.linspace(120, 150, 15)])
        b = np.column_stack([np.zeros(15), np.ones(15), np.linspace(150, 120, 15)])
        def order():
            _, valid, _ = pa.nm.geometry(a, b)
            return pa.crossings(a, b, valid)
        result = order()
        self.assertTrue(result["crossing"])
        self.assertTrue(result["reversal"])
        self.assertGreater(result["near"], 0)
        a[7, 2] = 0
        self.assertTrue(order()["reversal"])
        self.assertFalse(order()["crossing"])
        a[7, 2] = 300
        self.assertFalse(order()["crossing"])

    def test_same_windows_for_all_offsets_and_nested_origins(self):
        rng = np.random.default_rng(170)
        y = rng.normal(size=pa.nm.N)
        origins = []
        for ms in pa.ORIGINS:
            z = y[round(ms*pa.nm.SR/1000):]
            track = dp.estimate(z)
            self.assertEqual(len(track), pa.nm.F)
            data = pa.analyze(z, None)
            origins.append(dict(dry=data, echo=data))
        report = pa.summarize([dict(a="a", kind="single", origins=origins)])
        for n in pa.MINIMA:
            v = report["dry"][str(n)]["raw"]
            self.assertLessEqual(v["all"], v["multiple"])
            self.assertLessEqual(v["multiple"], v["any"])
            self.assertLessEqual(v["original"], v["any"])
        json.dumps(report, allow_nan=False)


if __name__ == "__main__":
    unittest.main()
