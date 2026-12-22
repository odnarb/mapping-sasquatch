"""Synthetic saturation and complete-clock tests."""
import unittest

import numpy as np

import vocal_clock_ties as ties


class Plateau(unittest.TestCase):
    def setUp(self):
        self.schedule = dict(whistle=np.array([1., 2.]), burst1=np.array([3., 4.]),
                             burst2=np.array([5., 6.]), burst3=np.array([7., 8.]),
                             observer=np.array([9.]), tail=np.array([10.]))

    def test_plateau_order_and_bounds(self):
        values = np.ones(1000, dtype="f")
        out = ties.plateau(values, self.schedule, [[1.]])
        self.assertEqual(len(out), 29)
        self.assertAlmostEqual(out[0,1], .225)
        self.assertAlmostEqual(out[-1,1], .785)
        s = ties.describe(out, [.505, 9.505])
        self.assertAlmostEqual(s["chosen_error_s"], .28)
        self.assertAlmostEqual(s["median_error_s"], 0.)
        self.assertAlmostEqual(s["oracle_min_error_s"], 0.)
        self.assertAlmostEqual(s["oracle_max_error_s"], .28)

    def test_disconnected_optima_and_true_winner(self):
        values = np.array([[.9999995,.5,9.5], [1.,1.,10.]])
        d = ties.describe(values, [.5,9.5])
        self.assertAlmostEqual(d["chosen_error_s"], .5)
        self.assertAlmostEqual(d["median_error_s"], .25)
        self.assertAlmostEqual(d["oracle_min_error_s"], 0.)
        self.assertEqual(d["count"], 2)

    def test_too_short(self):
        with self.assertRaises(ValueError):
            ties.plateau(np.zeros(140), self.schedule)


if __name__ == "__main__":
    unittest.main()
