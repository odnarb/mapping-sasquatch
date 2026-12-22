import unittest
import numpy as np
import vocal_stereo_delay as s


class DelayChecks(unittest.TestCase):
    def setUp(self):
        self.x = np.random.default_rng(32).normal(size=s.SR*6)

    def test_signed_shift(self):
        for lag in [-20, -3, 0, 8, 20]:
            out = s.profile(np.column_stack([self.x, -.7*np.roll(self.x,lag)]))
            self.assertAlmostEqual(out["fixed"]["energy_gain"], 1, places=10)
            for a in out["samples"]:
                self.assertEqual(a["fit_lags"], [lag,lag])
                self.assertEqual(a["gain"], [-.7,-.7])

    def test_delayed_switch(self):
        right = np.roll(self.x, -2)
        right[3*s.SR:] = np.roll(self.x, 9)[3*s.SR:]
        out = s.profile(np.column_stack([self.x,right]))
        self.assertLess(out["fixed"]["energy_gain"],.3)
        self.assertGreater(out["halves"]["energy_gain"],.99999)

    def test_withhold(self):
        z = np.column_stack([self.x,np.roll(self.x,5)])
        z[0:s.UNIT,1] = 100*np.roll(self.x, 9)[:s.UNIT]
        o = s.profile(z)["samples"][0]
        self.assertEqual(o["fit_lags"],[9,5])
        self.assertLess(abs(o["test_r"][0]), .1)

    def test_no_energy(self):
        a = s.profile(np.zeros((s.SR*2,2)))
        self.assertIsNone(a["fixed"])
        self.assertEqual(a["samples"],[])

    def test_independent(self):
        y = np.random.default_rng(7).normal(size=len(self.x))
        a = s.profile(np.stack([self.x,y],axis=1))
        self.assertLess(abs(a["per_second"]["energy_gain"]),.015)
