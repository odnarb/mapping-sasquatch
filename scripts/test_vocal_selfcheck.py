"""Synthetic controls for the offline same-track repeat screen."""
import unittest

import numpy as np

import vocal_selfcheck as screen


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.rng = np.random.default_rng(882)
        self.rate = screen.RATE
        n = self.rate * 4
        t = np.arange(n)/self.rate
        self.changing = self.rng.normal(0, .1, n) * (.55 + .45*np.sin(2*np.pi*1.3*t))

    def test_recovers_non_grid_offset_with_gain_and_inversion(self):
        x = self.rng.normal(0, .01, self.rate * 13)
        start = self.rate
        delay = 7*self.rate + 11
        n = len(self.changing)
        x[start:start+n] = self.changing
        x[start+delay:start+delay+n] = -.8*self.changing + self.rng.normal(0, .0001, n)
        result = screen.matches(x)
        self.assertEqual(len(result), 1)
        i, j, k, l, r, weakest = result[0]
        self.assertGreaterEqual(j-i, 2.)
        self.assertLessEqual(j, k)
        self.assertAlmostEqual(k-i, delay/self.rate)
        self.assertAlmostEqual(l-j, delay/self.rate)
        self.assertLess(r, -.99)
        self.assertGreaterEqual(weakest, .7)

    def test_stationary_copies_vetoed_even_at_exact_lag(self):
        n = len(self.changing)
        t = np.arange(n)/self.rate
        for steady in (np.zeros(n), self.rng.normal(0, .1, n),
                       np.sin(2*np.pi*301*t), (.6+.4*np.sin(2*np.pi*t))*np.sin(2*np.pi*301*t)):
            self.assertFalse(screen.changes(steady))
            self.assertEqual(list(screen.matched_spans(np.tile(steady, 2), n, [1, 170])), [])

    def test_no_overlap_or_trivial_lag(self):
        x = np.tile(self.changing, 3)
        for delay in (0, 40, screen.MIN_SPAN - 1):
            self.assertEqual(list(screen.matched_spans(x, delay, [1, 300])), [])
        hits = list(screen.matched_spans(x, len(self.changing), [1, 400]))
        self.assertTrue(hits)
        self.assertTrue(all(row[1] <= row[2] for row in hits))

    def test_two_second_minimum(self):
        exact = self.changing[:screen.MIN_SPAN]
        result = list(screen.matched_spans(np.tile(exact, 2), len(exact), [0, 70]))
        self.assertEqual(result[0][:4], (0, 2, 2, 4))
        self.assertEqual(list(screen.matched_spans(np.tile(exact, 2)[:-1], len(exact), [0, 70])), [])
        self.assertEqual(screen.matches(self.rng.normal(0, .1, 30*self.rate)), [])


if __name__ == "__main__":
    unittest.main()
