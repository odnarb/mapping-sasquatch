import unittest
from itertools import permutations

import numpy as np

import vocal_switch_skeptic as a
import vocal_switch_exact as other


class SwitchAudit(unittest.TestCase):
    def test_legal(self):
        seq = (1,1,0,0,2,2,2,4,0,3,3)
        order = a.collapse(seq)
        ok = [x for x in set(permutations(order))
              if x[0]==order[0] and x[-1]==order[-1] and a.collapse(x)==x]
        self.assertCountEqual(a.legal(seq),ok)
        self.assertEqual(list(a.legal((1,1,1))),[(1,)])

    def test_ordered_run_sizes(self):
        seq = (0,1,2,2,3)
        self.assertEqual(len(list(a.legal(seq))),2)
        self.assertEqual(list(a.legal(seq,True)),[(0,1,2,3)])

    def test_exact_support_and_scores(self):
        x = [(0,1,2,0),(2,2,3,4)]
        y = [(3,4,2,5,0),(0,1,2,1,4,0)]
        expected = other.exact(x,y,8,False)
        r = a.evaluate(x,y,detailed=True)
        self.assertAlmostEqual(r["value"],expected["bits"],places=8)
        for k in ("ties","better","total"):
            self.assertEqual(r[k],expected[k])
        self.assertAlmostEqual(r["reward"]-r["penalty"],r["value"])
        self.assertAlmostEqual(np.sum(r["cells"]["reward_vs_null_mean"]),
                               r["value"]-r["mean_bits"])
        for v in r["conditioned"].values():
            self.assertLessEqual(v["total"],r["total"])

    def test_masks_break_at_removed_item(self):
        rows = [dict(run=1,time=i,bin=i,within=i!=2) for i in range(5)]
        self.assertEqual(a.groups(rows,gated=True),[(0,1),(3,4)])
        self.assertEqual(a.groups(rows,[(2.,2.2)]),[(0,1),(3,4)])

    def test_frames_reproduce(self):
        rng = np.random.default_rng(141)
        audio = rng.normal(size=a.SR)
        frames = a.bins.envelopes(audio)[1]
        samples = [20,43,69]
        powers = frames[samples]
        centers = a.bins.hellinger(powers)
        events = [dict(time=a.bins.time_s(i)) for i in samples]
        np.testing.assert_array_equal(a.frame_labels(audio,events,centers,0),[0,1,2])

    def test_count_ties(self):
        v = a.rank(np.array([[.1,.2],[.1,.0]]),np.array([[3,1],[1,5]]))
        self.assertEqual(v["ties"],4)
        self.assertEqual(v["tail"],.5)


if __name__=="__main__":
    unittest.main()
