"""Tests for native phone-tier interpretation, no external inputs."""
import unittest

import numpy as np

import vocal_reviewed_anchors as r


def grid(values):
    rows = []
    for i,v in enumerate(values):
        rows.append(f'intervals [{i+1}]:\n xmin = {i/10}\n xmax = {(i+1)/10}\n text = "{v}"')
    return ('item [1]:\n name = "phones"\n intervals: size = '+str(len(values))+'\n'
            +'\n'.join(rows)+'\nitem [2]:\n name = "comments"\n text = "ignored"\n')


class ReviewedTimingTests(unittest.TestCase):
    def test_perceived_phone_and_stress_removal(self):
        self.assertEqual(r.phone("EY2"),("ey",None))
        self.assertEqual(r.phone("AE0, EH1*, S "),("eh","s"))
        self.assertEqual(r.phone("sil, AX, a"),("ax","a"))
        self.assertEqual(r.phone("D,sil,d"),("sil","d"))
        self.assertEqual(r.phone(""),("",None))
        with self.assertRaises(ValueError):
            r.phone("D,AH,d")
        with self.assertRaises(ValueError):
            r.phone("AH,err,z")

    def test_insertions_substitutions_and_uncertain_labels(self):
        data = grid(["sil","AH0","B,EH*,s","IH,sil,d","sil,AX,a","ER0,R,s","S,err,s","sp"])
        spans = r.tier(data,.8)
        np.testing.assert_allclose(spans["centers"],[.15,.25,.45])
        self.assertEqual(spans["edits"],dict(a=1,s=3,d=1,uncertain=1))
        self.assertEqual(spans["first"],.1)
        self.assertEqual(spans["last"],.7)

    def test_missing_or_misaligned_tiers(self):
        good = grid(["sp","AH1","sil"])
        for bad in (good.replace('"phones"','"words"'),good.replace("size = 3","size = 2"),
                    good.replace("xmin = 0.2","xmin = 0.21"),good+good):
            with self.assertRaises(ValueError):
                r.tier(bad,.3)
        with self.assertRaises(ValueError):
            r.tier(good,.301)

    def test_donor_normalization_keeps_different_phone_counts(self):
        labels = {}
        for i,s in enumerate(r.SPEAKERS):
            values = np.array([.2,.4,.6]) if i else np.array([.2,.6])
            labels[s,"u"] = dict(first=.1,last=.7,centers=values)
        controls = r.controls(labels)
        donors = controls[r.SPEAKERS[0],"u"][1]
        self.assertEqual(len(donors),11)
        self.assertTrue(all(len(t)==3 for t in donors))
        np.testing.assert_allclose(donors[0],[.2,.4,.6])


if __name__ == "__main__":
    unittest.main()
