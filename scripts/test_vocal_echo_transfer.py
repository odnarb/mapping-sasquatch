"""Offline tests. No real recordings or private outputs needed."""
import json
import unittest

import numpy as np

import vocal_echo_transfer as vt

va = vt.va


class Transfer(unittest.TestCase):
    def test_fixed_clock_replay_edges_floor_and_short_tail(self):
        n = va.N
        t = n/va.SR
        inp = np.repeat(np.array([1., -1.])[None, :], n//2, axis=0).ravel()
        y = np.concatenate([inp, inp, inp*1.e-5, inp, inp[:9]])
        out = list(vt.windows(y, [(t, 2*t)]))
        self.assertEqual([i for i, _, _ in out], [0, n, 2*n, 3*n])
        self.assertEqual([r for _, _, r in out], [None, "replay", "quiet", None])
        self.assertEqual(list(vt.windows(y[:n-1], [])), [])
        with self.assertRaises(ValueError):
            list(vt.windows(np.full(n, np.nan), []))

    def test_no_manipulation_of_field_or_animals(self):
        y = np.random.default_rng(41).normal(size=va.N)
        for group in ("field", "target", "comparison", "animal", "other"):
            cases = list(vt.variants("key", group, 0, y))
            self.assertEqual(len(cases), 1)
            name, original, lag, drift = cases[0]
            self.assertIs(original, y)
            self.assertEqual((name, lag, drift), ("original", None, 0.))

    def test_reproducible_paired_delays_without_mutation(self):
        y = np.random.default_rng(5).normal(size=va.N)
        before = y.copy()
        a = list(vt.variants("a", "human_mix", 0, y))
        b = list(vt.variants("a", "human_mix", 0, y))
        other = list(vt.variants("a", "human_mix", va.N, y))
        self.assertEqual(len(a), 5)
        self.assertEqual(len({entry[2] for entry in a[1:]}), 1)
        self.assertNotEqual(a[1][2], other[1][2])
        self.assertTrue(8 <= a[-1][-1] <= 48)
        for x1, x2 in zip(a, b):
            self.assertEqual(x1[0], x2[0])
            np.testing.assert_array_equal(x1[1], x2[1])
            self.assertEqual(x1[2:], x2[2:])
        np.testing.assert_array_equal(before, y)

    def test_lag_and_pitch_flags_match_original_audit(self):
        y = np.random.default_rng(384).normal(size=va.N)
        for name, z, expected, drift in vt.variants("test", "human", 0, y):
            record = vt.evaluate(z, expected, drift)
            base = va.trial(z, None, expected, vt.RULE)
            self.assertEqual(tuple(map(int, (record["alarm"], bool(record["at_start"]),
                             record["raw"], record["veto"], record["rescue"]))),
                             (base[0], base[1], base[4], base[5], base[6]))
            if name == "original":
                self.assertIsNone(record["in_range"])
            elif name == "static":
                self.assertTrue(record["in_range"])
                self.assertTrue(record["at_start"])
                self.assertEqual(record["lag"], expected)

    def test_aggregation_and_report_serialization(self):
        y = np.random.default_rng(12).normal(size=va.N)
        examples = dict(a=vt.inspect("a", "human", "speech", y, {}, []),
                        b=vt.inspect("b", "human", "speech", y, {}, [(0, .1)]),
                        c=vt.inspect("c", "field", "test", y[:100], {}, []))
        result = vt.summarize(examples)
        self.assertEqual(result["field"]["windows"], 0)
        self.assertEqual(result["field"]["variants"], {})
        group = result["human"]
        self.assertEqual((group["clips"], group["usable"], group["windows"]), (2, 1, 1))
        self.assertEqual(group["excluded"], dict(replay=1, quiet=0))
        self.assertEqual(group["variants"]["static"]["new_alarm"], 1)
        self.assertEqual(group["variants"]["static"]["at_start"], 1)
        self.assertIn("human/speech", vt.summarize(examples, True))
        json.dumps(dict(examples=examples, result=result), allow_nan=False)


if __name__ == "__main__":
    unittest.main()
