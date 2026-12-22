import itertools
from collections import Counter
import unittest
import numpy as np
import vocal_switch_order as s


class ConditionalTests(unittest.TestCase):
    def test_enumeration(self):
        for length in range(1,7):
            for seq in itertools.product(range(3),repeat=length):
                x = s.labels(seq)
                law = s.FixedRuns(seq)
                if len(x)<3:
                    self.assertEqual(law.unrank(0), x)
                    self.assertEqual(law.size,1)
                    continue
                expected = set((x[0],*v,x[-1]) for v in itertools.permutations(x[1:-1]))
                expected = {v for v in expected if v == s.labels(v)}
                self.assertEqual(law.size,len(expected))
                self.assertEqual({law.unrank(i) for i in range(law.size)},expected)

    def test_uniform_expansion(self):
        x = [0,0,1,1,2,0,2]
        counts = lambda a: Counter(i for i,j in zip(a,a[1:]) if i==j)
        variants = [a for a in set(itertools.permutations(x)) if a[0]==0 and a[-1]==2 and counts(a)==counts(x)]
        weights = Counter(s.labels(a) for a in variants)
        self.assertEqual(len(weights),s.FixedRuns(x).size)
        self.assertEqual(len(set(weights.values())),1)

    def test_margins(self):
        seqs = [[0,2,1,1,0,2],[2,1,0,3,2],[1,1,1],[1,0,1]]
        g = s.Sample(seqs,4,12)
        for m in g.draw(500):
            self.assertEqual(int(m.trace()),0)
            for axis in (0,1):
                np.testing.assert_array_equal(m.sum(axis),g.observed.sum(axis))
            np.testing.assert_allclose(s.baseline(m),s.baseline(g.observed))

    def test_large(self):
        seq = list(range(12))
        law = s.FixedRuns(seq)
        self.assertEqual(law.size,3628800)
        g = s.Sample([seq],12,5)
        draws = g.draw(40)
        self.assertGreater(len(np.unique(draws,axis=0)),1)
        self.assertTrue(np.all(draws.sum((1,2))==11))

    def test_zero_support(self):
        a = [[0,0,0,0],[0,1,0,1]]
        sig, _ = s.study([a,a,a],2,25,234)
        for r in sig:
            self.assertEqual(r["tail"],1.)
            self.assertAlmostEqual(r["bits_per_switch"],0.)

    def test_impossible(self):
        with self.assertRaises(ValueError):
            s.FixedRuns([])
        with self.assertRaises(ValueError):
            s.FixedRuns([0,1,2]).unrank(1)
