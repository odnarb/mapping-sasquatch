import tempfile
import unittest
from pathlib import Path

import numpy as np

import vocal_fusion_agreement as a


def example(x):
    return {k:list(x) for k in a.METHODS}


class Agreement(unittest.TestCase):
    def test_wrapped_pair_counted_once(self):
        x = np.array([.5,.7])
        y = np.array([.01,.2,.99])
        result = a.shifted(x,y,np.array([.5,.9]),1.)
        np.testing.assert_array_equal(result,[2,0])

    def test_random_rotation_matches_direct(self):
        rng = np.random.default_rng(10)
        for i in range(10):
            grid = np.arange(0,1.01,.08)
            x,y = (grid[rng.random(len(grid))>.2] for _ in "ab")
            shifts = rng.random(37)
            scores = a.shifted(x,y,shifts,1.)
            expected = [np.any(abs(x[:,None]-((y+d)%1))<=.0300001,axis=1).sum() for d in shifts]
            np.testing.assert_array_equal(scores,expected)

    def test_empty_and_invalid(self):
        self.assertIsNone(a.pool([a.whole(example([]),example([]),1.,0)])["energy"]["f1"])
        with self.assertRaises(ValueError):
            a.close(np.array([.1,.15]),np.array([]))
        with self.assertRaises(ValueError):
            a.crop(example([.2]),"energy",0.,1.,0.)

    def test_clock_and_cut(self):
        plan = dict(lo=.25,hi=1.25,s=1.01,t=.1)
        x = np.array([.14,.25,.9,1.25])
        test = a.pool([a.unit(example(x),example(x*1.01+.1),plan,13)])
        self.assertEqual(test["energy"]["pairs"],2)
        self.assertEqual(test["combined"]["close"],2)
        self.assertEqual(test["paired_delta"]["minus_median_shift"],0.)

    def test_support_counts(self):
        x = dict(energy=[.1,.2],combined=[.1,.2,.3,.4])
        y = dict(energy=[.1,.3],combined=[.12,.2,.3,.4])
        z = a.pool([a.whole(x,y,1.,14)])["combined"]
        self.assertEqual(z["pairs"],4)
        self.assertEqual(z["close"],3)
        self.assertEqual([z[k] for k in ("both","neither","source_only","ref_only")],[1]*4)

    def test_original_model_call(self):
        from vocal_fusion_controls import apply
        from vocal_segment_controls import fixtures
        _,x,_ = next(fixtures())
        model = dict(name="combined",coefficients=[1.]*22,intercept=.1,cutoff=.4)
        self.assertEqual(a.field.peaks(x,model),apply(x,{"combined":model}))

    def test_write_once(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)/"out.json"
            a.field.write_once(path,dict(a=1))
            a.field.write_once(path,dict(a=1))
            with self.assertRaises(ValueError):
                a.field.write_once(path,dict(a=2))
