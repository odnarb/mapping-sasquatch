"""Generated recordings test the full 44.1 kHz fixed-delay search."""
import unittest

import numpy as np

import vocal_native_dense as dense

S = dense.STEP


class NativeDense(unittest.TestCase):
    def test_subgrid_delay_negative_gain_and_tile_boundary(self):
        rng = np.random.default_rng(812)
        x = rng.normal(size=(10*S, 2))
        # First planted 200 ms frame straddles the reference tile boundary.
        offset = dense.DEC*(dense.TILE-100) + 4
        y = rng.normal(size=(offset+9*S, 2))
        y[offset:offset+6*S] = .034 - .8*x[2*S:8*S]
        result = dense.search(x, y)
        self.assertEqual(result["probe_count"], 9)
        self.assertEqual(len(result["offsets"]), 1)
        r = result["offsets"][0]
        self.assertEqual(r["lag_samples"], offset-2*S)
        self.assertEqual(r["polarity"], -1)
        self.assertEqual(len(r["intervals"]), 1)
        block = r["intervals"][0]
        self.assertEqual(block["query_start_s"], .2)
        self.assertEqual(block["query_end_s"], .8)
        self.assertEqual(block["reference_start_sample"], offset)
        self.assertEqual(block["reference_end_sample"], offset+6*S)
        self.assertEqual([hit["center_s"] for hit in result["probes"]], [.3,.4,.5,.6,.7])

    def test_lag_rounding_residuals(self):
        rng = np.random.default_rng(291)
        x = rng.normal(size=(6*S, 2))
        for lag in range(-dense.DEC//2, dense.DEC//2+1):
            y = np.roll(x, lag, axis=0)
            hit = dense.verify(x, y, 2*S, 2*S)
            self.assertIsNotNone(hit)
            self.assertEqual(hit["lag_samples"], lag)
            self.assertEqual(hit["polarity"], 1)

    def test_negative_and_partial_controls(self):
        rng = np.random.default_rng(22)
        x, y = rng.normal(size=(2, 6*S, 2))
        self.assertEqual(dense.search(x, y)["probes"], [])
        self.assertEqual(dense.search(x, y*0)["probes"], [])
        # Plant only the fitted 100 ms. The wider context must reject it.
        sl = slice(2*S-S//2, 2*S+S//2)
        y[sl] = x[sl]
        self.assertIsNone(dense.verify(x, y, 2*S, 2*S))
        self.assertIsNone(dense.verify(x, y, S-1, 2*S))
        self.assertIsNone(dense.verify(x, y, 2*S, 5*S+1))
        y = x.copy()
        y[:, 0] = np.roll(y[:, 0], 2)
        self.assertIsNone(dense.verify(x, y, 2*S, 2*S))

    def test_half_cycle_alias_veto(self):
        t = np.arange(6*S)
        x = np.sin(2*np.pi*t[:, None]/50)
        x = x + np.random.default_rng(409).normal(0, .005, (len(t), 2))
        # A strong tone supports a misleading, polarity-inverted half-cycle fit.
        hit = dense.verify(x, x, 2*S, 2*S+25)
        self.assertEqual(hit["lag_samples"], 25)
        self.assertEqual(hit["polarity"], -1)
        self.assertEqual(dense.nearby_lags(x, x, 2*S, 25), [0, 0])
        self.assertEqual(dense.nearby_lags(x, x, S, 0), [0, 0])
        self.assertEqual(dense.nearby_lags(x, x, 5*S, 0), [0, 0])

    def test_peak_matches_simple_reference(self):
        a, b = np.random.default_rng(218).normal(size=(2, 100))
        a = a[:78]
        scores = [np.corrcoef(a, b[i:i+len(a)])[0,1] for i in range(len(b)-len(a)+1)]
        self.assertEqual(dense.local_peak(a, b), np.argmax(np.abs(scores)))
        self.assertIsNone(dense.local_peak(a*0, b))
        self.assertIsNone(dense.local_peak(a, b*0))
        with self.assertRaises(ValueError):
            dense.local_peak(b, a)

    def test_bounds(self):
        for x in (np.zeros(100), np.zeros((2*S, 2)), np.full(2*S, np.nan)):
            with self.assertRaises(ValueError):
                dense.coarse_signal(x)
        x = np.zeros(2*S)
        with self.assertRaises(ValueError):
            list(dense.proposals(x, x, tile=0))
        self.assertEqual(list(dense.proposals(x, x)), [])


if __name__ == "__main__":
    unittest.main()
