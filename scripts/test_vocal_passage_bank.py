"""Invariants for an absent-template bank. No media needed."""
from itertools import combinations
import unittest

import numpy as np

import vocal_passage_bank as bank


class BankTests(unittest.TestCase):
    def test_all_passages_have_exactly_one_template_in_text(self):
        np.testing.assert_array_equal(bank.labels(),np.repeat(np.arange(16),4))

    def test_subset_probability_matches_exhaustive_selection(self):
        for n in range(1,8):
            for hits in range(n+1):
                for k in range(1,n+1):
                    choices = list(combinations(range(n),k))
                    p = sum(any(j < hits for j in row) for row in choices)/len(choices)
                    self.assertAlmostEqual(bank.probability(hits,n,k),p)
        with self.assertRaises(ValueError):
            bank.probability(6,5,1)

    def test_duplicate_time_and_template_detections_count_once(self):
        alarm = np.zeros((1,15,7,9),dtype=bool)
        alarm[0,0,0,8] = True
        alarm[0,1,1,0] = True
        alarm[0,2,1,8] = True
        self.assertEqual(bank.merged(alarm),1)
        alarm[0,3,4,5] = True
        self.assertEqual(bank.merged(alarm),2)

    def test_single_and_bank_hour_denominators(self):
        x = np.ones((2,15,7,9))
        x[0,:3,2,1] = 0
        d = bank.below_cutoff(x,.5)
        self.assertEqual(d["individual_alarms"],3)
        self.assertEqual(d["one_or_more"],1)
        self.assertAlmostEqual(d["expected_percent"]["1"],10.)
        self.assertAlmostEqual(d["expected_percent"]["15"],50.)
        self.assertAlmostEqual(d["union_per_hour"],3600/(2*6.4))
        self.assertAlmostEqual(d["single_per_hour"],3*3600/(2*6.4*15))

    def test_new_match_is_label_free_and_matches_previous_diagonal(self):
        rng = np.random.default_rng(72)
        p = bank.p
        refs = rng.normal(size=(4,3,p.bench.LENGTH))
        x = rng.normal(size=(5,p.LONG))
        model = dict(intercept=.5,coefficients=[.2]*5)
        all_scores = bank.match(x[0],bank.gallery(refs),model)
        anchors = p.bench.windows(p.bench.normalize(refs[2]))
        old = p.score(x,anchors,{"models": {p.METHODS[0]: model}})
        for key in p.METHODS:
            np.testing.assert_allclose(all_scores[key][2],old[key][0],atol=1.e-10)


if __name__ == "__main__":
    unittest.main()
