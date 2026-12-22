import unittest

import numpy as np
import vocal_turn_controls as tc
import vocal_turn_noise as err


class NoiseTests(unittest.TestCase):
    fixture = [(1, 6, "A"), (5, 7, "B"), (6, 9, "C"), (10, 13, "B"), (65, 68, "A")]

    def test_clean_replays_fft(self):
        stat, _, exp = tc.compare(tc.tracks(self.fixture), 10, np.random.default_rng(17))
        x = err.sample(err.prepare(self.fixture, 10), 0, 0, 0, 3, np.random.default_rng(41))
        for row in x:
            np.testing.assert_allclose(row, np.r_[stat[:4], stat[:2]-exp[:2]], atol=1e-14)

    def test_binary_full_swap_changes_no_pairs(self):
        t = err.prepare([(a,b, "A" if c == "C" else c) for a,b,c in self.fixture], 2)
        rng = np.random.default_rng(91)
        a = err.sample(t, 1, 0, 0, 3, rng)
        b = err.sample(t, 0, 0, 0, 3, rng)
        np.testing.assert_array_equal(a, b)

    def test_brute_jitter_on_wrapped_endpoints(self):
        spec = err.prepare(self.fixture, 10)
        n, speakers, *_ = spec
        x = err.sample(spec, 0, 0, 10, 500, np.random.default_rng(12))
        deltas = np.random.default_rng(12).integers(-10, 11, (500,len(self.fixture)))
        for row, delta in zip(x, deltas):
            lags = [(a + delta[i] - b - delta[j] + n//2)%n - n//2
                    for i, (a, _, _) in enumerate(self.fixture)
                    for j, (_, b, _) in enumerate(self.fixture) if speakers[i] != speakers[j]]
            expected = [sum(1 <= d <= 5 for d in lags),sum(-5 <= d <= -1 for d in lags),lags.count(0)]
            np.testing.assert_allclose(row[:3], np.array(expected)/len(self.fixture))

    def test_bad_input(self):
        with self.assertRaises(ValueError):
            err.prepare([(2,5,"A"), (3,8,"B")], 2)
        with self.assertRaises(ValueError):
            err.sample(err.prepare(self.fixture, 0), 0, 1, 0, 20, np.random.default_rng(31))
