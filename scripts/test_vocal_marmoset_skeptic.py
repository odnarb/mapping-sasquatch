from itertools import permutations
import unittest

import numpy as np

import vocal_marmoset_skeptic as a
import vocal_marmoset_choice as c


class Sanity(unittest.TestCase):
    def test_complete_strings(self):
        word = "AAPPKA"
        valid = {"".join(p) for p in permutations(word)
                 if np.array_equal(a.table(p).diagonal(),a.table(word).diagonal())}
        self.assertCountEqual(a.paths(word),valid)

    def test_run_multiplicity(self):
        word = "TKAPAAPPPP"
        orders,block,n = a.admissible(word)
        self.assertEqual((len(orders),n),(5,8))
        self.assertTrue(a.runs(word) in block)
        self.assertTrue(block<=set(orders))

    def test_independent_fit(self):
        for x in [np.zeros((6,6)),np.arange(36).reshape(6,6)*a.OFF]:
            np.testing.assert_allclose(a.fit(x),c.estimate(x),atol=1e-7)

    def test_generator(self):
        words = ["ATTA","TAAT","AA","KKPPS"]
        _,mat,w = a.generator(words)
        np.testing.assert_allclose(mat.sum(1),1.)
        np.testing.assert_allclose((mat*a.OFF)/(1-mat.diagonal())[:,None],
                                   (w*a.OFF)/(1-w)[:,None])

    def test_coupled_modes(self):
        words = ["SKAP","SSKAAAP","TKAP","TKKAP"]
        rows = [a.src.Bout(str(i),"a","b","before",max(1,i),w)
                for i,w in enumerate(words)]
        _,_,_,_,weight = a.orbit(rows)
        self.assertEqual(weight["uniform"].sum(),16)
        self.assertEqual(weight["recording_tied"].sum(),8)
        self.assertEqual(weight["caller_tied"].sum(),4)

    def test_fold_and_brute_uncollapsed_score(self):
        words = ["SKAP","SSKAAAP","TKAP","TKKAP"]
        rows = [a.src.Bout(str(i),str(i*2),str(i*2+1),"before",1,w)
                for i,w in enumerate(words)]
        details,indices,choices,grid,weight = a.orbit(rows)
        y = a.measure(rows,indices,choices,grid)
        def brute(words):
            terms = []
            for i,w in enumerate(words):
                others = sum(a.table(z) for j,z in enumerate(words) if j!=i)
                _,base,full = a.src.models(others)
                terms.append((np.log2(full/base)*a.table(w)).sum()/(len(w)-1))
            return float(np.mean(terms))
        self.assertAlmostEqual(y[0,0],brute(words))
        runs = [[v for v in a.paths(w) if v[0]==w[0] and v[-1]==w[-1]] for w in words]
        expected = [brute(x) for x in a.product(*runs)]
        np.testing.assert_allclose(np.sort(y[1:,0]),sorted(expected),atol=1e-12)

    def test_rank_multiplicity_and_tie(self):
        q = a.rank(np.array([.3,.3,.6,.1]),np.array([2,1,4]))
        self.assertEqual(q["lower_median"],.1)
        self.assertEqual(q["extreme"],3)
        self.assertEqual(q["total"],7)

    def test_endpoint_substitution(self):
        previous = [dict(tail=.035,control="counts"),
                    dict(tail=.8,control="runs_and_ends",
                         holdout="dyad",source_weight="published")]
        new = {"dyad_published":{"counts":{"test":{"tail":.05}}}}
        result = a.replace_endpoints(previous,new,"test")
        self.assertAlmostEqual(result["dyad_published"],.07)


if __name__=="__main__":
    unittest.main()
