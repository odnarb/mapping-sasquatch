"""Independent replay checks on generated symbolic runs."""
import unittest

import numpy as np

import vocal_bin_skeptic as s
import vocal_bin_order as original


class Skeptic(unittest.TestCase):
    def test_no_bridge(self):
        seq = [dict(run=1, bin=i, time=.3*i, within=i!=3) for i in range(7)]
        runs = s.sequences(seq, spans=[(.57,.64)], gated=True)
        self.assertEqual([a.tolist() for a in runs], [[0,1],[4,5,6]])

    def test_distinct_run_edges(self):
        t = s.observed([np.array([0,1,0]), np.array([2,0])], 3)
        np.testing.assert_array_equal(t, [[0,1,0],[1,0,0],[1,0,0]])
        self.assertAlmostEqual(float(s.gains(t,t)[0]), np.sum(s.information(t,t)[0])/3)
        with self.assertRaises(ValueError):
            s.gains(t, np.zeros_like(t))

    def test_monte_carlo_reconstruction(self):
        rng = np.random.default_rng(818)
        groups = [[rng.integers(0,8,size=n) for n in (2,3,5,8)] for _ in range(3)]
        for method in ("within","fixed_ends","reverse"):
            table = original.trial(groups,8,method,403,2156)[:,:,:2]
            result = s.replay(groups, method, 2156, 403)
            np.testing.assert_allclose(result["bits"], table[0])
            np.testing.assert_allclose(result["tail"], (table>=table[0]-1e-10).mean(0))
            np.testing.assert_allclose(result["median_null"], np.median(table[1:],axis=0))


if __name__=="__main__":
    unittest.main()
