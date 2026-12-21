import unittest

from vocal_reuse_index import disjoint, union, intersects, native_spans, path_spans, summarize


def window(t):
    return dict(center_s=t, start_s=t-.4, end_s=t+.4, passes_mask=True)


class IndexTests(unittest.TestCase):
    def test_union_avoids_double_count(self):
        self.assertEqual(union([(1,3), (0,1), (2,3), (2.5,5)]), [[0,5]])
        self.assertFalse(intersects(5,6,[(1,5)]))
        self.assertTrue(intersects(5,6,[(1,5)], .05))
        with self.assertRaises(ValueError):
            union([(3,3)])

    def test_earliest_finish(self):
        self.assertEqual(disjoint([window(t) for t in (1.5,1,1.8,2.4)]), [1,1.8])

    def test_both_clocks_and_time_scales(self):
        r = dict(query="a", reference="b", sr=1000,
                 offsets=[dict(intervals=[dict(query_start_s=1, query_end_s=2,
                                      reference_start_sample=3400, reference_end_sample=4400)])])
        self.assertEqual(list(native_spans(r)), [("a", (1,2), "fixed"), ("b", (3.4,4.4), "fixed")])
        r["paths"] = [dict(first=.4,last=1.6,rate=.99,offset_s=2,summary={"supported": True})]
        self.assertEqual(list(path_spans(r)), [("a", (0,2), "path"), ("b", (2,3.98), "path")])

    def test_layers_and_previous_omission(self):
        windows = [window(k) for k in range(1,7)]
        windows[-1]["passes_mask"] = False
        out = summarize(windows, dict(fixed=[(.8,1)], partial=[(1.8,2)], path=[(3,3.5)],
                                      weak=[(4.41,4.51)]))
        self.assertEqual(out["canonical"]["count"], 5)
        self.assertEqual(out["fixed"]["centers"], [2,3,4,5])
        self.assertEqual(out["native"]["centers"], [3,4,5])
        self.assertEqual(out["strict"]["centers"], [4,5])
        self.assertEqual(out["sensitivity"]["centers"], [5])
