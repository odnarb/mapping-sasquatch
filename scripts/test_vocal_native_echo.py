"""Generated single- and two-channel repeats, with unequal stereo delays."""
import unittest

import numpy as np

import vocal_native_echo as e


class NativeEcho(unittest.TestCase):
    def test_independent_channels_and_offsets(self):
        rng = np.random.default_rng(761)
        x = rng.normal(size=(e.SR, 2))
        i, j = 10*e.BIN, 36*e.BIN
        delays = (12289, 12298)
        for c, lag in enumerate(delays):
            x[i+lag:j+lag, c] = (1-2*c)*.89*x[i:j, c]
        hits = e.search(x)["offsets"]
        self.assertEqual(len(hits), 2)
        for c, hit in enumerate(hits):
            self.assertEqual(hit["lag_samples"], delays[c])
            self.assertEqual(hit["polarity"], 1-2*c)
            self.assertEqual(hit["channel"], c)
            span = hit["intervals"][0]
            self.assertEqual(span["query_start_s"], .10)
            self.assertEqual(span["query_end_s"], .36)
            self.assertEqual(span["reference_start_sample"], i+delays[c])
            self.assertAlmostEqual(span["sd_ratio"], .89)

    def test_run_length_and_quiet_rejection(self):
        y = np.random.default_rng(5).normal(size=e.SR)
        lag = 22551
        for i, j in ((5,9), (13,18), (19,26)):
            y[i*e.BIN+lag:j*e.BIN+lag] = y[i*e.BIN:j*e.BIN]
        spans = e.intervals(y, lag, 1)
        self.assertEqual([(s["query_start_s"], s["query_end_s"]) for s in spans],
                         [(.13,.18), (.19,.26)])
        self.assertEqual(e.intervals(y*0, lag, 1), [])
        self.assertEqual(e.intervals(y, lag, -1), [])
        self.assertEqual(list(e.candidates(y[:e.STEP])), [])
        with self.assertRaises(ValueError):
            e.intervals(y, 0, 1)

    def test_random_absence_and_pearson(self):
        x = np.random.default_rng(37).normal(size=(e.SR, 2))
        self.assertEqual(e.search(x)["offsets"], [])
        self.assertAlmostEqual(float(e.correlation(x[:,0],x[:,1])),
                               np.corrcoef(x.T)[0, 1])


if __name__ == "__main__":
    unittest.main()
