"""Numerical QA with generated arrays. No speech engine or recordings required."""
import unittest

import numpy as np

import vocal_benchmark as b
from vocal_sensitivity import check, remove_level


class Controls(unittest.TestCase):
    def test_missing_ties_and_wrong_sentence(self):
        report = b.evaluate(np.array([[.8,.6,.4,.2], [.4,.4,.2,.2],
                                      [.8,.3,.5,.2], [-2.,-2.,-2.,-2.]]))
        self.assertEqual((report["top1"],report["missing"]), (1,1))
        self.assertIsNone(report["rows"][-1][0])
        with self.assertRaises(ValueError):
            b.evaluate(np.ones((1, 2)))

    def test_whole_normalized_and_level_invariant(self):
        rng = np.random.default_rng(91)
        t = np.arange(b.SR*2)/b.SR
        y = rng.normal(0,.01,len(t)) + .25*np.sin(2*np.pi*(220 + 110*t)*t)
        for level_only in (True,False):
            x = b.sequence(y,level_only)
            self.assertAlmostEqual(np.linalg.norm(x),1.)
            np.testing.assert_allclose(x,b.sequence(.2*y,level_only),atol=1e-6)
        with self.assertRaises(ValueError):
            b.sequence(np.zeros(b.SR))

    def test_removes_only_the_level_direction(self):
        rng = np.random.default_rng(42)
        x = rng.normal(size=(3,12,17))
        x /= np.linalg.norm(x, axis=(1,2), keepdims=True)
        db = rng.normal(size=(3,12))
        db[0,:] = 4.0
        e, r, f = remove_level(x,db)
        np.testing.assert_allclose(r[0],x[0])
        self.assertEqual(f[0],0)
        self.assertTrue(np.all((f>=0) & (f<=1)))
        np.testing.assert_allclose((r*e[:,:,None]).sum(axis=1),0,atol=1e-12)
        np.testing.assert_allclose(np.linalg.norm(r,axis=(1,2)),1.)

    def test_stale_winner_cannot_be_substituted(self):
        rng = np.random.default_rng(89)
        x = rng.normal(size=(3,12,17))
        x /= np.linalg.norm(x, axis=(1,2), keepdims=True)
        a = (np.arange(3), x, *remove_level(x, rng.normal(size=(3,12))))
        one = tuple(v[:1] for v in a)
        expected = {"windows":[3,1], "review":[dict(a_s=0,b_s=0,cosine=1.)]}
        self.assertEqual(check(a,one,expected)["residual_rank"],1)
        expected["review"][0]["a_s"] = 2
        with self.assertRaises(ValueError):
            check(a,one,expected)


if __name__ == "__main__":
    unittest.main()
