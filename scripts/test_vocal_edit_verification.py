import unittest
import numpy as np
import vocal_edit_verification as v


class TimingControls(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(3)
        self.y = rng.normal(size=v.SR*4)
        self.x = self.y[:v.STEP].copy()
        self.i = v.SR
        self.y[self.i:self.i+v.STEP] = -.57*self.x

    def test_delay_and_sign(self):
        r,d,delta,hit = v.verify(self.x,self.y,self.i-228)
        self.assertTrue(hit)
        self.assertEqual(delta,228)
        self.assertAlmostEqual(d,-1)
        self.assertAlmostEqual(r,-1)

    def test_split(self):
        self.y[self.i+v.TEST:self.i+v.STEP]=self.y[-(v.STEP-v.TEST):]
        r,d,delta,hit = v.verify(self.x,self.y,self.i-228)
        self.assertFalse(hit)
        self.assertEqual(delta,228)
        self.assertLess(max(abs(r),abs(d)), .12)

    def test_silence_and_edges(self):
        self.assertIsNone(v.verify(self.x,self.y,0))
        self.assertFalse(v.verify(0*self.x,self.y,self.i)[-1])

    def test_paths(self):
        self.y[self.i:2*self.i] = self.y[:self.i]
        p = dict(a="a",b="b",rate=1,offset=1,begin=.1,end=1)
        r = v.verify_path(self.y,self.y,p,shifts=(0,1.5))
        self.assertEqual(r["samples"]["0"]["hits"],9)
        self.assertEqual(r["samples"]["1.5"]["hits"],0)
        self.assertEqual(r["samples"]["0"]["runs"],[[.1,1.]])
