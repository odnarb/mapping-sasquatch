import unittest

import numpy as np

import vocal_fusion_attribution as v


class Attribution(unittest.TestCase):
    def test_near_edges(self):
        rows = [dict(time=t) for t in [.1,.3,.501,.7]]
        flags = v.labels(rows,dict(energy=[.13,.269,.48]),"energy")
        np.testing.assert_array_equal(flags,[True,False,True,False])

    def test_no_bridging(self):
        rows = [dict(run=i,bin=k) for i,k in [(1,3),(1,2),(1,4),(2,0),(2,1)]]
        edges = v.edges(rows,[True,False,True,False,False])
        self.assertEqual(edges.sum(),3)
        self.assertEqual(edges[0,0,1],1)
        self.assertEqual(edges[1,3,2],1)
        self.assertEqual(edges[1,2,4],1)
        self.assertFalse(edges[:,3,4].sum())
        self.assertFalse(edges[:,4,0].sum())

    def test_sum_matches_full_information(self):
        x,y = np.random.default_rng(0).integers(0,6,size=(2,3,8,8))
        stats = v.transfer(x,y)
        keys = ("neither","one","both")
        for col in ("bits","bits_vs_repeat"):
            self.assertAlmostEqual(stats["all"][col],sum(stats[k][col] for k in keys))
        observed = v.skeptic.gains(x.sum(0),y.sum(0))
        np.testing.assert_allclose(observed,[stats["all"][k] for k in (
            "per_transition","per_transition_vs_repeat")])

    def test_empty_subset(self):
        x = np.ones((3,8,8),int)
        x[0] = 0
        stats = v.transfer(x,x)
        self.assertIsNone(stats["restricted_neither"])
        self.assertEqual(stats["neither"]["events"],0)
