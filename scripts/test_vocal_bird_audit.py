"""Offline regression and exhaustive small-table checks."""
from collections import Counter
from itertools import combinations
from math import comb
import unittest

import vocal_bird_audit as a


class BirdAuditTests(unittest.TestCase):
    def test_exact_binary_and_multigroup_by_direct_assignment(self):
        for events, sizes in (([2, 1], [3, 4]), ([0, 2, 1], [2, 2, 3]),
                              ([1, 1, 1, 0], [1, 2, 2, 2]), ([2, 3], [2, 3])):
            slots = [j for j, size in enumerate(sizes) for _ in range(size)]
            counts = Counter()
            for allocation in combinations(range(len(slots)), sum(events)):
                group = Counter(slots[i] for i in allocation)
                counts[tuple(group[j] for j in range(len(sizes)))] += 1
            observed = counts[tuple(events)]
            expected = sum(x for x in counts.values() if x<=observed)/sum(counts.values())
            self.assertAlmostEqual(a.exact(events, sizes), expected)
            self.assertEqual(a.exact(events, sizes), a.exact(events[::-1], sizes[::-1]))

    def test_published_likelihood_ratios_as_cross_checks(self):
        checks = a.audit()["likelihood_checks"]
        self.assertEqual(round(checks["approach_lrt_df4"]["likelihood_ratio"], 2), 30.66)
        self.assertEqual(round(checks["wing_lrt_df1"]["likelihood_ratio"], 2), 2.38)
        self.assertEqual(a.likelihood_ratio([0, 0], [10, 15]), 0.)

    def test_alternative_tables_and_bounds(self):
        report = a.audit()
        cw = report["separate"]["CW-ID"]
        gt = report["separate"]["GT-ID"]
        self.assertEqual(cw["two_group_comparator_subsets"], 15)
        self.assertEqual(cw["minimum_over_subsets_diagnostic"]["exact"], comb(16,3)/comb(64,3))
        self.assertEqual(cw["matched_D_only"]["exact"], 2*comb(16,3)/comb(32,3))
        self.assertLess(gt["matched_D_and_controls"]["exact"], .001)
        self.assertGreater(cw["matched_D_and_controls"]["exact"], .001)
        self.assertGreater(cw["four_groups"]["exact"], .05)
        for item in report["pooled_or_omnibus"].values():
            self.assertLess(item["exact"], .001)

    def test_reconstructed_joint_digest_and_input_guards(self):
        header = ["treatment\tapproach\twing\r\n"]
        rows = []
        for group, (n, approach, wing, both) in a.COUNTS.items():
            for key, value in zip(("00", "01", "10", "11"),
                                  (n-approach-wing+both, wing-both, approach-both, both)):
                rows.extend([f"{group}\t{key[0]}\t{key[1]}\r\n"]*value)
        self.assertEqual(len(rows), 96)
        self.assertEqual(a.read_counts(header+rows[::-1]), a.COUNTS)
        for invalid in ([], rows, header+rows[:-1], header+rows+["GT-ID\t1\t2"]):
            with self.assertRaises(ValueError):
                a.read_counts(invalid)

    def test_refuse_impossible_or_overlapping_contrasts(self):
        for events, sizes in (([1], [3]), ([2, 1], [1, 2]), ([-1, 3], [1, 3])):
            with self.assertRaises(ValueError):
                a.exact(events, sizes)
        with self.assertRaises(ValueError):
            a.contrast([("CW-ID",), ("CW-ID", "BN")])


if __name__ == "__main__":
    unittest.main()
