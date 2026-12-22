import unittest

import numpy as np

from vocal_bin_order import sequences, permute, tables, predict, adjust, trial


class BinOrderTest(unittest.TestCase):
    def test_singletons_and_missing(self):
        rows = [dict(run=k,bin=v) for k,v in [(1,2),(2,1),(2,3),(3,4)]]
        out = sequences(rows)
        self.assertEqual(len(out),1)
        self.assertEqual(out[0].tolist(),[1,3])

    def test_nulls(self):
        rng = np.random.default_rng(410)
        x = np.array([0,1,2,2,3,4])
        for mode in ("within","fixed_ends","reverse"):
            z = permute(x,128,rng,mode)
            np.testing.assert_array_equal(z[0],x)
            np.testing.assert_array_equal(np.sort(z,axis=1),np.tile(x,(129,1)))
            if mode=="fixed_ends":
                self.assertTrue((z[:,0]==0).all() and (z[:,-1]==4).all())
            if mode=="reverse":
                self.assertEqual(len(np.unique(z,axis=0)),2)

    def test_covariate_counts(self):
        seq = [np.array([0,1,0,0]),np.array([1,1])]
        t,p = tables(seq,2,10,np.random.default_rng(1),"within")
        np.testing.assert_array_equal(t[0],[[1,1],[1,1]])
        np.testing.assert_array_equal(p[0],[[1,0],[1,1],[1,0]])
        self.assertTrue(np.all(t.sum((1,2))==4))
        self.assertTrue(np.all(p.sum((1,2))==4))

    def test_known_direction(self):
        seq = [np.tile(np.arange(3),6)]*10
        a = tables(seq,3,20,np.random.default_rng(21),"within")
        b = tables(seq,3,20,np.random.default_rng(22),"within")
        scores = predict(a,b)
        self.assertGreater(scores[0,0],1.4)
        self.assertGreater(scores[0,1],.9)
        self.assertTrue((scores[1:,0]<scores[0,0]).all())
        np.testing.assert_array_equal(trial([seq]*3,3,"within",12,7),
                                      trial([seq]*3,3,"within",12,7))

    def test_holm(self):
        tests = [dict(tail=v) for v in (.01,.012,.25,.55)]
        adjust(tests)
        self.assertEqual([v["holm"] for v in tests],[.04,.04,.5,.55])
