import unittest

import numpy as np

from vocal_clock_search import assess, grid, held, onset, shuffle_gaps, TRAIN, TEST


def example():
    return dict(whistle=np.array([1.,2.]),burst1=np.array([4.,4.5,6.,7.7]),
                burst2=np.array([10.1,12.,15.]),burst3=np.array([17.3,18.1,19.1]),
                observer=np.array([20.,21.3]),tail=np.array([22.,23.5,24.7]))


class ClockTest(unittest.TestCase):
    def test_permutation_preserves_boundaries_and_gaps(self):
        x = example()
        values = shuffle_gaps(x,np.random.default_rng(52))
        for k in TRAIN:
            n = len(x[k])
            np.testing.assert_allclose(values[[0,n-1]], x[k][[0,-1]])
            np.testing.assert_allclose(sorted(np.diff(x[k])),sorted(np.diff(values[:n])))
            values = values[n:]

    def test_planted_opening_and_holdout_independence(self):
        x = example()
        rng = np.random.default_rng(641)
        curves = [rng.uniform(0,.02,6000).astype("f") for _ in range(3)]
        pos = 621
        rate = .995
        for k in TRAIN+TEST:
            idx = pos+np.rint((x[k]-x["whistle"][0])*rate*100).astype(int)
            curves[1][idx] = 1.
        scales = np.array([[.995,1.],[.5,.505]])
        out = assess(curves,x,17,31,scales=scales)
        self.assertEqual(out["primary"],0)
        self.assertEqual(out["observed"][0][1:], (1,pos,rate))
        self.assertEqual(out["test_score"],1.)
        for k in TEST:
            curves[1][pos+np.rint((x[k]-1.)*rate*100).astype(int)] = 0
        clean = assess(curves,x,1,31,scales=scales)
        self.assertEqual(out["observed"][0],clean["observed"][0])
        self.assertEqual(clean["test_score"],0.)

    def test_track_edge(self):
        x = example()
        self.assertFalse(grid([np.zeros(1900)],x,1.))
        self.assertTrue(grid([np.zeros(1900)],x,.5))

    def test_onsets(self):
        db = np.full(400,-60.)
        db[75:100] = -40
        v = onset(db)
        self.assertEqual(v[75],1.)
        self.assertEqual(v[220],0.)
        self.assertFalse(onset(db-40).any())
