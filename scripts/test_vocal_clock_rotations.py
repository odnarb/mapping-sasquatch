"""Small checks of rotation, reversal and clock arithmetic."""
import unittest

import numpy as np

import vocal_clock_rotations as r


class Rotations(unittest.TestCase):
    def setUp(self):
        self.s = dict(whistle=np.array([1., 2.]), burst1=np.array([3., 3.41, 4.17, 4.5]),
                      burst2=np.array([6., 7., 7.5]), burst3=np.array([9., 10., 11.2]),
                      observer=np.array([12., 13.]), tail=np.array([14., 15.]))

    def test_rotation_retains_endpoints_and_adjacency(self):
        a = r.variant(self.s, (1,0,0))
        b = r.variant(self.s, (1,0,0), reverse=True)
        np.testing.assert_allclose(a[:4], [3.,3.76,4.09,4.5])
        np.testing.assert_allclose(b[:4], [3.,3.33,4.09,4.5])
        np.testing.assert_allclose(r.variant(self.s, (0,0,0)),
                                   np.concatenate([self.s[k] for k in r.clocks.TRAIN]))

    def test_exact_half_frame(self):
        # Centiseconds 241 and 317 at half rate become ties and round to even.
        x = np.zeros(1200, dtype="f")
        x[121+np.array([100,120,158,175,250,300,325,400,450,510])] = 1.
        result = r.exact_fit([x], self.s)
        self.assertEqual(result[:4], (1., 0, 121, .5))
        with self.assertRaises(ValueError):
            r.exact_fit([x[:100]], self.s)

    def test_resolution_validation(self):
        np.testing.assert_array_equal(r.ticks([1.11, .01], 100), [111,1])
        for x in (1.004, np.nan):
            with self.assertRaises(ValueError):
                r.ticks(x, 100)


if __name__ == "__main__":
    unittest.main()
