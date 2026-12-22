import unittest
import numpy as np

from vocal_acoustic_bins import assign, hellinger, fit, agreement


class BinTests(unittest.TestCase):
    def test_level_and_order(self):
        x = np.random.default_rng(7).random((100,12))
        np.testing.assert_allclose(hellinger(x),hellinger(x*20),atol=1e-10)
        a,b = fit(hellinger(x),8),fit(hellinger(x[::-1]),8)
        np.testing.assert_allclose(a,b)
        self.assertEqual(a.shape,(8,12))
        with self.assertRaises(ValueError):
            fit(hellinger(x[:2]),4)

    def test_run_breaks(self):
        x = np.eye(12)[:6]
        t = np.array([1,1.2,1.6,1.8,2.5,2.8])
        r = assign(t,x,x[:4],.1,[(1.31,1.39),(2.4,2.6)],3)
        self.assertEqual([v["run"] for v in r],[1,1,2,2,3])
        self.assertEqual([v["within"] for v in r],[True,True,True,True,False])

    def test_same_wave(self):
        e = {"env4":(np.array([.3,.6]),np.eye(12)[:2])}
        paths = [dict(a="a",b="b",lo=.1,hi=.8,t=0.,s=1.)]
        r = agreement(paths,dict(a=e,b=e),np.eye(12)[:2],1,"env4")
        self.assertEqual(r["all"]["same"],2)
        self.assertEqual(r["all"]["marginal"],.5)
