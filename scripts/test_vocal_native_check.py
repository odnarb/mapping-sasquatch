"""Independent stereo replay tests with generated signals only."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

import vocal_native_check as check


class NativeCheck(unittest.TestCase):
    def test_sign_and_gain(self):
        rng = np.random.default_rng(181)
        x = rng.normal(size=(3*check.SR, 2))
        lag = check.SR+415
        y = np.vstack([rng.normal(size=(lag, 2)), -.35*x+.21])
        result = check.verify(x, y, 1.5, 1)
        self.assertEqual(result["sample_lags"], [lag, lag])
        self.assertTrue(result["accepted"])
        self.assertEqual(result["polarity"], -1)
        np.testing.assert_allclose(result["raw"], [-1, -1])
        self.assertLess(np.max(np.abs(result["reference_shift"])), .1)
        self.assertTrue(np.allclose(result["aligned_neighbors"], -1))

    def test_center_alone_cannot_pass(self):
        rng = np.random.default_rng(19)
        x, y = rng.normal(size=(2, 3*check.SR, 2))
        q = 15*check.STEP
        sl = slice(q-check.STEP, q+check.STEP)
        y[sl] = x[sl]
        result = check.verify(x, y, 1.5, 0)
        self.assertEqual(result["sample_lags"], [0, 0])
        self.assertFalse(result["accepted"])
        self.assertLess(max(abs(z) for z in result["before"]+result["after"]), .1)

    def test_disagreement_and_no_signal(self):
        x = np.random.default_rng(8).normal(size=(3*check.SR, 2))
        y = x.copy()
        y[:, 1] = np.roll(y[:, 1], 17)
        result = check.verify(x, y, 1.5, 0)
        self.assertEqual(result["sample_lags"], [0, 17])
        self.assertFalse(result["accepted"])
        self.assertFalse(check.verify(x, x*0, 1.5, 0)["accepted"])
        self.assertFalse(check.verify(x, x, .1, 0)["accepted"])
        self.assertIsNone(check.peak(np.zeros(50), np.arange(200)))
        with self.assertRaises(ValueError):
            check.peak(np.ones(500), np.ones(100))

    def test_scan_joins_bins_and_preserves_gaps(self):
        rng = np.random.default_rng(9)
        s = check.STEP
        x = rng.normal(size=(60*s, 2))
        y = rng.normal(size=x.shape)
        # lag = -11. This crosses the boundary between memory chunks.
        for i, j in [(1, 2), (47, 54), (55, 60)]:
            y[i*s-11:j*s-11] = x[i*s:j*s]
        spans = check.scan(x, y, -11, 1)
        self.assertEqual([(r["query_start_s"], r["query_end_s"]) for r in spans],
                         [(.1, .2), (4.7, 5.4), (5.5, 6.)])
        self.assertEqual(spans[-1]["reference_end_sample"], 60*s-11)
        self.assertFalse(check.scan(x, y, -11, -1))
        self.assertFalse(check.scan(x, x*0, 0, 1))

    def test_peak_matches_brute_force(self):
        rng = np.random.default_rng(300)
        x, y = rng.normal(size=17), rng.normal(size=153)
        expected = np.argmax([abs(np.corrcoef(x, y[i:i+17])[0, 1])
                              for i in range(len(y)-16)])
        self.assertEqual(check.peak(x, y), expected)

    def test_exact_short_matches_are_not_full_matches(self):
        rng = np.random.default_rng(49)
        x, y = rng.normal(size=(2, 3*check.SR, 2))
        sl = slice(14*check.STEP, 16*check.STEP)
        y[sl] = x[sl]
        self.assertTrue(check.verify(x, y, 1.5, 0, 200)["accepted"])
        self.assertFalse(check.verify(x, y, 1.5, 0, 400)["accepted"])
        self.assertFalse(check.verify(x, y, 1.5, 0, 800)["accepted"])
        with self.assertRaises(ValueError):
            check.verify(x, y, 1.5, 0, 300)

    def test_coalescing_channel_passes_keeps_nonverified_short_seeds(self):
        with TemporaryDirectory() as tmp:
            station = Path(tmp)
            row = dict(source="a", reference="b", check=None, verified=True,
                       center=2.5, reference_center=7.123, channel=0)
            primary = [row, dict(row, check="b", center=5), dict(row, center=9, verified=False)]
            alt = [dict(row, channel=1, reference_center=7.120), dict(row, center=6, channel=1)]
            for suffix, items in [("primary", primary), ("alt", alt)]:
                (station/f"b_{suffix}.json").write_text(json.dumps(
                    {"reference": "b", "proposals": items}), encoding="utf8")
            seeds = check.groups(station)
            self.assertEqual(set(seeds), {("a", "b")})
            self.assertEqual(set(seeds["a", "b"][2.5, 5]), {0, 1})
            self.assertEqual(seeds["a", "b"][9, -2], [])
            self.assertEqual(seeds["a", "b"][6, 1], [1])
            self.assertNotIn((5, 2), seeds["a", "b"])
            self.assertFalse(check.groups(station, query="c"))


if __name__ == "__main__":
    unittest.main()
