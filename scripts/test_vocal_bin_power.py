"""Exact empirical composition and planted order controls."""
import unittest

import numpy as np

import vocal_bin_power as p


class Power(unittest.TestCase):
    def test_constraints(self):
        rng = np.random.default_rng(109)
        x = np.array([1,0,2,0,2,4,5,1,1])
        for mode in ("within","fixed_ends"):
            for rule in ("uniform","repeat","switch","next","prior"):
                y = p.planted(x, mode, rule, 137, rng)
                np.testing.assert_array_equal(np.sort(y, axis=1), np.tile(np.sort(x),(137,1)))
                if mode == "fixed_ends":
                    np.testing.assert_array_equal(y[:,[0,-1]], np.tile(x[[0,-1]],(137,1)))
        with self.assertRaises(ValueError):
            p.planted(x,"bad","repeat",1,rng)

    def test_bias_direction_and_unavailable_target(self):
        rng = np.random.default_rng(82)
        x = np.array([0,0,1,2,3])
        for rule, target in (("repeat",0),("next",1)):
            y = p.planted(x, "fixed_ends", rule, 5000, rng)
            self.assertAlmostEqual(float((y[:,1]==target).mean()),20/22,delta=.025)
        # AC08-08 is unavailable; the first label 0 cannot favor its predecessor.
        y = p.planted(x,"fixed_ends","prior",5000,rng)
        self.assertAlmostEqual(float((y[:,1]==2).mean()),1/3,delta=.025)

    def test_uniform_orbit_and_exact_enumeration(self):
        x = [np.array([1,0,1]), np.array([0,2])]
        self.assertEqual(p.arrangement_count(x,"within"),6)
        self.assertEqual(p.arrangement_count(x,"fixed_ends"),1)
        report = p.exact_external([x,x,x])
        self.assertEqual(report["arrangements"],6)
        self.assertTrue(all(1<=v<=6 for v in report["rank"]))

    def test_tail_ties(self):
        y = p.tails(np.array([1.,2.,3.,4.]),np.array([1.,2.,2.,3.]))
        np.testing.assert_allclose(y,[1.,.8,.4,.2])


if __name__=="__main__":
    unittest.main()
