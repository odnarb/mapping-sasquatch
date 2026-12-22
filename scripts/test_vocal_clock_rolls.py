"""Test wraparound, paired rolls and score identity checks without recordings."""
import unittest

import numpy as np

import vocal_clock_rolls as r


class Rolls(unittest.TestCase):
    def test_wraparound_interpolation(self):
        x = np.arange(4.)
        np.testing.assert_array_equal(r.roll(x, 3, 5, 1.), [3.,0.,1.,2.,3.])
        np.testing.assert_allclose(r.roll(x, 3, 5, .5), [3.,1.5,0.,.5,1.])
        with self.assertRaises(ValueError):
            r.roll(x, 3, 5, 1.2)

    def test_common_draw_preserves_markers(self):
        s = dict(whistle=np.array([1.,2.]), burst1=np.array([4.,5.,7.]),
                 burst2=np.array([11.,12.,13.]), burst3=np.array([16.,17.]),
                 observer=np.array([18.,19.]), tail=np.array([22.,23.]))
        carrier = np.sin(np.arange(12349)*.1)
        a, x = r.design(s, carrier, 1., 10, 1.)
        b, y = r.design(s, carrier, 1., 10, .8)
        np.testing.assert_array_equal(a, b)
        self.assertFalse(np.array_equal(next(x)[1], next(y)[1]))
        other, _ = r.design(s, carrier, 1., 11, 1.)
        self.assertFalse(np.array_equal(a, other))

    def test_reproduction_rejects_changed_values(self):
        result = dict(best=.75, fit_rate=1., test_score=.2, alignment_error_s=.1,
                      localized=True, recovered=False)
        r.reproduce(result, result.copy())
        with self.assertRaises(ValueError):
            r.reproduce(result, dict(result, test_score=.9))
        with self.assertRaises(ValueError):
            r.reproduce(result, dict(result, recovered=True))


if __name__ == "__main__":
    unittest.main()
