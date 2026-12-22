import unittest

import numpy as np

from vocal_release_agreement import distinct, pair, shifted, compare, METHODS


class AgreementTest(unittest.TestCase):
    def test_allocate_overlap(self):
        rows = [dict(a="a",b="b",lo=1,hi=5),dict(a="a",b="d",lo=4,hi=7),
                dict(a="a",b="e",lo=1.1,hi=2.9)]
        v = distinct(rows)
        self.assertEqual([(w["lo"],w["hi"]) for w in v],[(1.2,4.8),(5.2,6.8)])

    def test_unique(self):
        x = np.array([1.,2.,3.])
        y = np.array([1.03,2.05,2.98])
        a,b = pair(x,y)
        self.assertEqual(a.tolist(),[0,2])
        self.assertEqual(b.tolist(),[0,2])
        with self.assertRaises(ValueError):
            pair(x,np.array([.99,1.01]))

    def test_wrap_boundary_counted_once(self):
        a = np.array([.5])
        b = np.array([0.,.999])
        self.assertLessEqual(shifted(a,b,1).max(),1)

    def test_speed_correction(self):
        def mock(t,f):
            return ({k:np.array(t) for k in METHODS},
                    {x:dict(center_hz=y,octave_flag=i==0) for i,(x,y) in enumerate(zip(t,f))})
        rows = [dict(a="a",b="b",s=.9,t=3.,lo=0,hi=2)]
        z = {("a",0):mock([.5,1.5],[180,180]),("b",0):mock([3.45,4.35],[200,400])}
        out = compare(rows,z,0)["env4"]
        self.assertEqual(out["pairs"],2)
        self.assertEqual(out["agreement50"],1)
        self.assertEqual(out["octave_flips"],1)
        self.assertEqual(out["octave_jump"],[1,0,0,1])
