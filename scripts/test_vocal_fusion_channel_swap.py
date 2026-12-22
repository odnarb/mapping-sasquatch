import unittest
import numpy as np

import vocal_fusion_channel_swap as c


class Swaps(unittest.TestCase):
    def test_axes(self):
        x = np.zeros((2,2,2,2,2))
        x[1] += .5
        x[:,1] -= 1.
        x[:,1,1] += 2.
        value = c.contrast(x)
        np.testing.assert_allclose(value["train_centers"]["mean"],[.5,.5])
        np.testing.assert_allclose(value["train_spectrum"]["mean"],[0.,0.])
        self.assertEqual(value["test_centers"]["at_alternate"],[2.,2.])
        self.assertEqual(value["test_spectrum"]["maximum"],[0.,0.])

    def test_identical_channels(self):
        fixed = np.arange(64).reshape(8,8)
        values = {name:{(i,j):fixed for i in (0,1) for j in (0,1)}
                  for name in (c.A,c.B)}
        result = c.measured(values)
        gains = np.asarray(result["gains"])
        self.assertEqual(gains.shape,(2,2,2,2,2))
        np.testing.assert_allclose(gains-gains[0,0,0,0],0.)

    def test_time_held_constant(self):
        p = np.zeros((50,12))
        p[1,3] = 1.
        p[5,6] = 1.
        events = [dict(run=1,time=.025),dict(run=2,time=.065)]
        model = dict(centers=np.eye(12)[:8],gate2=1.)
        out = c.swap(events,p,model)
        self.assertEqual(out,[dict(**events[0],bin=3),dict(**events[1],bin=6)])
        with self.assertRaises(ValueError):
            c.swap(events,p[:3],model)
