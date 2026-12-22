"""Interval-coloring bounds and single-stream counterexamples without GAP data."""
import itertools
import unittest

import numpy as np

import vocal_timing_skeptic as s


def occupancy(a,b):
    return {t for i,j in zip(a,b) for t in range(i,j)}


class TimingSkeptic(unittest.TestCase):
    def test_decimal_clock(self):
        self.assertEqual(s.ticks("01:09.5"), 695)
        self.assertEqual(s.ticks("00:00.0"), 0)
        for t in ("00:60.0", "12:00", "-1:00.0", "01:01.12"):
            with self.assertRaises(ValueError):
                s.ticks(t)

    def test_bounds_equal_exhaustive_interval_coloring(self):
        rng = np.random.default_rng(1761)
        tested = 0
        for _ in range(24):
            a = np.sort(rng.integers(0,18,6))
            b = a+rng.integers(1,7,6)
            for k in (2,3):
                conflicts = [(i,j) for i,j in itertools.combinations(range(6),2) if b[i]>a[j]]
                legal = [q for q in itertools.product(range(k),repeat=6)
                         if all(q[i]!=q[j] for i,j in conflicts)]
                if not legal:
                    with self.assertRaises(ValueError):
                        s.bounds(a,b,k)
                    continue
                tested += 1
                changes = [sum(x!=y for x,y in zip(q,q[1:]))/5 for q in legal]
                z = s.bounds(a,b,k)
                self.assertAlmostEqual(z["min_change"], min(changes))
                self.assertAlmostEqual(z["max_change"], max(changes))
        self.assertGreater(tested, 10)

    def test_long_enclosing_interval_forces_stay(self):
        a,b = np.array([1,2,4]),np.array([7,3,5])
        z = s.bounds(a,b,2)
        self.assertEqual(z["forced_changes"], 1)
        self.assertEqual(z["forced_stays"], 1)
        self.assertEqual(s.bounds(a,b,3)["forced_stays"], 0)

    def test_nested_serialization_preserves_starts_and_coverage(self):
        a,b = np.array([1,1,3,7,12,18]),np.array([2,10,4,8,15,20])
        x,y = s.serialize(a,b)
        np.testing.assert_array_equal(x, np.unique(a))
        np.testing.assert_array_equal(y, [3,7,10,15,20])
        self.assertEqual(occupancy(x,y),occupancy(a,b))
        self.assertTrue(np.all(x[1:]>=y[:-1]))
        self.assertEqual(s.gap_stats(x,y)["near"], .75)
        self.assertEqual(s.gap_stats(*s.merge(a,b,2))["near"], 0.)

    def test_fixed_cuts_create_apparent_immediate_handoffs(self):
        a,b = np.array([1,2,40]), np.array([18,30,65])
        x,y = s.cut_busy(a,b,5)
        self.assertEqual(occupancy(a,b),occupancy(x,y))
        self.assertTrue(np.all(y-x<=5))
        self.assertGreater(s.gap_stats(x,y)["near"], .8)
        with self.assertRaises(ValueError):
            s.cut_busy(a,b,0)

    def test_rotation_preserves_within_speaker_gaps(self):
        # Distinct starts. A common phase wraps two intervals but should
        # change none of the circular quantities, including serialized gaps.
        a,b = np.array([0,2,10,14,24]), np.array([6,9,12,18,30])
        labels = np.array([0,1,0,1,0])
        offsets = np.tile(np.arange(30)[:,None],(1,2))
        z = s.circular(a,b,labels,offsets)
        for row in z.values():
            np.testing.assert_allclose(row, row[0])
        self.assertAlmostEqual(z["overlap"][0], .2)
        self.assertAlmostEqual(z["switch"][0], .8)
        self.assertAlmostEqual(z["near"][0], .6)

    def test_invalid_intervals(self):
        for a,b in (([0,3],[1,3]),([2,1],[4,2]),([0.,1.],[1.,2.])):
            with self.assertRaises(ValueError):
                s.validate(np.array(a), np.array(b))

    def test_independent_generation_preserves_duration_and_gap_multisets(self):
        a,b = np.array([0,2,10,14,24]), np.array([6,9,12,18,30])
        labels = np.array([0,1,0,1,0])
        starts,durations = s.independent(a,b,labels,40,np.random.default_rng(231))
        self.assertGreater(len(np.unique(starts[:,0])), 10)
        for speaker in (0,1):
            use = labels==speaker
            expected = np.diff(np.r_[a[use],a[use][0]+30])-(b-a)[use]
            for x,y in zip(starts[:,use],durations[:,use]):
                order = np.argsort(x)
                onset = x[order]
                gap = np.diff(np.r_[onset,onset[0]+30])-y[order]
                np.testing.assert_array_equal(np.sort(y),np.sort((b-a)[use]))
                np.testing.assert_array_equal(np.sort(gap),np.sort(expected))


if __name__=="__main__":
    unittest.main()
