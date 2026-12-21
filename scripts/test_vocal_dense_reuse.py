import unittest
from itertools import combinations_with_replacement

import numpy as np

from vocal_dense_reuse import series, plan, SR


class DenseTest(unittest.TestCase):
    def test_exhaustive_pairs(self):
        inv = [dict(id=key, seconds=s) for key, s in zip("abcde", [20, 30, 12, 12, 5])]
        selected = {"b", "d"}
        def pairs(remaining):
            return [tuple(sorted((a["id"], b["id"]))) for a, group in plan(inv, selected, remaining)
                    for b in group]
        left, right = pairs(False), pairs(True)
        self.assertFalse(set(left) & set(right))
        self.assertEqual(len(right), len(set(right)))
        self.assertEqual(set(left+right), set(combinations_with_replacement("abcde", 2)))

    def test_centers_boundaries(self):
        y = np.random.default_rng(41).normal(size=SR)
        q = list(series("test", y))
        self.assertEqual([k["center"] for k,x,_ in q], [.4, .5, .6])
        for k,x,_ in q:
            self.assertEqual(len(x), int(.8*SR))

    def test_silent_and_short(self):
        self.assertEqual(list(series("test", np.zeros(SR))), [])
        self.assertEqual(list(series("test", np.ones(SR//2))), [])
