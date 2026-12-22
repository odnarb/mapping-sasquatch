import unittest
import numpy as np

import vocal_delay_ablation as a


class DelayAblations(unittest.TestCase):
    def test_native_samples(self):
        x = np.random.default_rng(1).normal(size=a.NATIVE*3)
        for lag in (-13,4,32):
            l, r = a.native_lag(np.column_stack([x,-np.roll(x,lag)]))
            np.testing.assert_array_equal(l,np.full((3,2),lag))
            np.testing.assert_allclose(r,1,atol=1e-10)

    def test_two_delays(self):
        x = np.random.default_rng(10).normal(size=a.sd.SR*4)
        y = np.roll(x,4)
        y[2*a.sd.SR:] = np.roll(x, -5)[2*a.sd.SR:]
        stats = a.sd.moments(np.column_stack([x,y]))
        self.assertAlmostEqual(a.test_model(stats,True,False),1.)
        self.assertLess(a.test_model(stats,False,True), .56)
        for local in [True,False]:
            n = np.arange(len(stats))
            expected = a.sd.evaluate(stats,n if local else n*0)[0]
            self.assertAlmostEqual(a.test_model(stats,local,local),expected["energy_gain"])

    def test_variable_level(self):
        x = np.random.default_rng(3).normal(size=a.sd.SR*4)
        y = np.roll(x,4)
        y[2*a.sd.SR:] *= .1
        stats = a.sd.moments(np.column_stack([x,y]))
        self.assertAlmostEqual(a.test_model(stats,False,True),1.)
        self.assertLess(a.test_model(stats,True,False),.7)

    def test_match(self):
        x = a.match([dict(start_s=0,fit_lags=[0,2])],np.array([[0,0]]),np.ones((1,2)))
        self.assertEqual(x["within_100us"],1)
        self.assertEqual(x["valid"],2)
