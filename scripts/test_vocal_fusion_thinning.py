import unittest

import numpy as np

import vocal_fusion_thinning as v


def events(times, runs=None):
    if runs is None:
        runs = [1]*len(times)
    return [dict(time=t,run=g,bin=i%8) for i,(t,g) in enumerate(zip(times,runs))]


class TestThinning(unittest.TestCase):
    def test_histograms_keep_counts(self):
        pairs = np.array([[0,1,1,7,63],[55,6,8,16,7]])
        x = v.histogram(pairs)
        self.assertEqual(x.shape,(2,8,8))
        self.assertEqual(x[0,0,1],2)
        self.assertEqual(x[1,6,7],1)
        np.testing.assert_array_equal(x.sum((1,2)),[5,5])

    def test_shared_preserves_gaps(self):
        x = v.encoding(events([.1,.2,.4,.5,.7,.8]))
        y = v.encoding(events([.1,.2,.3,.4,.5,.7,.8],[1,1,1,1,1,2,2]))
        i,j = v.shared(x,y)
        np.testing.assert_array_equal(i,[0,2,4])
        # j indexes the remaining edges, not the left endpoint positions.
        np.testing.assert_array_equal(j,[0,3,4])
        np.testing.assert_array_equal(y[1][j],[0,3,5])

    def test_missing_and_disjoint(self):
        with self.assertRaises(ValueError):
            v.encoding(events([.1,.15]))
        x = v.encoding(events([.1,.2]))
        y = v.encoding(events([.5,.6]))
        self.assertFalse(len(v.shared(x,y)[0]))

    def test_aligned_gain_matches_original(self):
        seq = events([.1,.2,.4,.7])
        data = v.analyze(seq,seq,np.ones((8,8)),1)
        self.assertEqual(data["counts"],[3,3])
        self.assertEqual(data["selected"],data["alternate"])
        self.assertEqual(data["shared"]["difference"],[0.,0.])
        self.assertEqual(data["cyclic"]["at_or_below_alternate"],[3,3])
