import unittest

import numpy as np

from vocal_digits import evaluate, set_cost, noisy, representation


class DigitsTest(unittest.TestCase):
    def test_other_voice_excludes_self(self):
        d = np.tile(1.-np.eye(10),(6,6))
        for i in range(6):
            d[i*10:(i+1)*10,i*10:(i+1)*10] = np.eye(10)
        self.assertEqual(evaluate(d)["correct"],60)
        self.assertEqual(evaluate(d,True)["correct"],0)
        self.assertEqual(evaluate(np.zeros_like(d))["mean_rank"],10)

    def test_order_free(self):
        x = np.random.default_rng(6).normal(size=(6,40,8))
        d = set_cost(x, x[:,::-1])
        np.testing.assert_allclose(np.diag(d),0,atol=1e-10)
        np.testing.assert_allclose(d,d.T,atol=1e-10)

    def test_features_scale_and_duration(self):
        x = np.random.default_rng(6).normal(size=5300)
        a, r, u = representation(x)
        self.assertEqual(a.shape,(40,24))
        np.testing.assert_allclose(u,representation(-.01*x)[2],atol=1e-9)
        np.testing.assert_allclose(r.mean(0),0,atol=1e-10)
        self.assertAlmostEqual(float(np.mean(u*u)),1.)
        with self.assertRaises(ValueError):
            representation(np.zeros(500))

    def test_noise_level(self):
        rng = np.random.default_rng(4)
        x = rng.normal(size=4000)
        x -= x.mean()
        for level in (12.,0.,-6.):
            y = noisy(x,level,rng)
            self.assertAlmostEqual(20*np.log10(np.linalg.norm(x)/np.linalg.norm(y-x)),level)
