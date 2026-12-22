import unittest
import itertools
import numpy as np
import vocal_switch_exact as e
import vocal_switch_order as s


class ExactChecks(unittest.TestCase):
    def test_multiplicity(self):
        a = [[0,1,2,0,3,0],[1,2,1]]
        t, n = e.options(a,4)
        self.assertEqual(sum(n), e.count(a))
        self.assertGreater(max(n),1)
        for m in t:
            self.assertEqual(m.sum(),7)

    def test_direct_enumeration(self):
        a = [[0,1,2,0,3,0]]
        b = [[0,3,2,1,2,0]]
        train = s.edges(a[0],4)
        test = s.edges(b[0],4)
        base = s.baseline(train)
        ref = s.score(train,test,base)
        for hold in (True,False):
            z = e.exact(a,b,4,hold)
            def perms(x):
                rows = {(x[0],*seq,x[-1]) for seq in itertools.permutations(x[1:-1])}
                return [s.edges(seq,4) for seq in rows if s.labels(seq)==seq]
            xx = [train] if hold else perms(a[0])
            scores = np.array([s.score(i,j,base) for i in xx for j in perms(b[0])])
            self.assertEqual(z["total"],len(scores))
            self.assertEqual(z["better"],int(sum(scores>ref+1e-10)))
            self.assertAlmostEqual(z["tail"],float((scores>=ref-1e-10).mean()))

    def test_conditioned_constant(self):
        x = e.exact([[0,0,1]],[[0,1,1,0]],4,False)
        self.assertEqual(x["tail"],1.)
        self.assertEqual(x["test_tables"],1)
