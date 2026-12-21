import unittest

from vocal_refined_queue import refine
from vocal_reuse_index import summarize


class TestRefined(unittest.TestCase):
    def test_censor_both_sides_of_repeat(self):
        windows = [dict(center_s=t,start_s=t-.4,end_s=t+.4,passes_mask=True) for t in (1,2,3)]
        record = dict(query="a",reference="a",sr=1000,offsets=[dict(intervals=[
            dict(query_start_s=.95,query_end_s=1.13,reference_start_sample=1950,reference_end_sample=2130)])])
        previous = summarize(windows,{})
        after = refine(windows,previous,record)
        self.assertEqual(after["removed"],[1,2])
        self.assertEqual(after["strict"]["packed"],[3])
        self.assertEqual(previous["strict"]["packed"],[1,2,3])
        self.assertFalse(previous["spans"]["partial"])

    def test_reject_cross_track(self):
        with self.assertRaises(ValueError):
            refine([],{},dict(query="a",reference="b"))
