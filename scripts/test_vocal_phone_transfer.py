import unittest

import numpy as np
import vocal_phone_transfer as p


def sample(prompt, labels):
    rng = np.random.default_rng(prompt)
    return p.Clips(np.repeat([prompt], len(labels)), np.array(labels), np.ones(len(labels)),
                   p.norm(rng.normal(size=(len(labels), p.BINS))),
                   p.norm(rng.normal(size=(len(labels), p.PARTS, p.BINS))))


class PhoneTests(unittest.TestCase):
    def test_distance_symmetry(self):
        a, b = sample(1, ["a","b","c"]), sample(2, ["c","d"])
        one = dict(p.distances(a,b,batch=1))
        for name, matrix in p.distances(b,a):
            np.testing.assert_allclose(matrix.T, one[name], atol=1e-10)

    def test_weighted_paths(self):
        a = np.array([[1.,6.,4.],[2.,3.,1.],[1.,1.,1.]])
        self.assertAlmostEqual(p.warp(a,0), np.trace(a)/3)
        # Costs of visited cells, twice on the initial cell and diagonal steps.
        def walk(i,j):
            if i == j == 0:
                return 2*a[0,0]
            choices = []
            if i>0 and j>0:
                choices.append(walk(i-1,j-1)+2*a[i,j])
            if i>0:
                choices.append(walk(i-1,j)+a[i,j])
            if j>0:
                choices.append(walk(i,j-1)+a[i,j])
            return min(choices)
        self.assertAlmostEqual(p.warp(a,2),walk(2,2)/6)

    def test_nonpause(self):
        f, times = p.features(np.random.default_rng(5).normal(size=p.SR))
        rows = [(0,.1,"x"), (.1,.3,"pau"), (.3,.4,"a"), (.4,.7,"b")]
        a = p.bank([("one",rows,f,times)], 2)
        self.assertEqual(list(a.phone), ["a b"])
        with self.assertRaises(ValueError):
            p.bank([("one",rows,f,times)], 3)
        rows[1] = (.1,.3,"ssil")
        self.assertEqual(list(p.bank([("one",rows,f,times)], 2).phone), ["a b"])
        with self.assertRaises(ValueError):
            p.bank([("one",rows,f,times)], 0)

    def test_mask_and_ties(self):
        a = sample(1, ["a","b"])
        b = sample(2, ["a","b","a"])
        b.prompt[0] = 1
        ans = p.scores(a,b,np.array([[0,.5,.5],[0,1,2]]),True)
        np.testing.assert_allclose(ans, [[.5,1,.5,.5,2],[1,1,1,.5,2]])

    def test_absent(self):
        a = sample(1, ["z"])
        b = sample(2, ["x","y"])
        self.assertEqual(list(p.scores(a,b,np.array([[1., 0]]),True)[0]), [0,0,0,0,2])

    def test_calibration_excludes_test(self):
        known = np.array([[.3,0,0,0,2],[.1,0,0,0,2]])
        probe = np.array([[.1,0,0,0,2],[.08,1,1,.5,2]])
        rec = {("a",True): {(0,1):known,(2,3):probe,(3,2):probe}}
        x = p.summarize(rec)[0]
        self.assertEqual(x["cutoff"], .1)
        self.assertEqual(x["accepted_absent"], 0)
        self.assertEqual(x["accepted_correct"], 2)
