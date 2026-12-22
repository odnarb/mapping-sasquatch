"""New phrase bank invariants without speech generation."""
import re
import unittest

import numpy as np

import vocal_bank_validation as v


class ValidationTests(unittest.TestCase):
    def test_new_phrases_and_absent_variants(self):
        old = {word for source in (v.p.FAMILIES,v.bench.FAMILIES)
               for lines in source.values() for line in lines for word in line.split()}
        terms = [word for line in v.FAMILIES for word in line.split()]
        self.assertEqual(len(set(terms)),60)
        self.assertFalse(set(terms)&old)
        contexts = set()
        targets = [line.split()[:2] for line in v.FAMILIES]
        rows = list(v.jobs())
        self.assertEqual(len(rows),165)
        for row in rows:
            tokens = re.findall("[a-z]+",row["text"].lower())
            hits = [sum(tokens[i:i+2]==target for i in range(len(tokens)-1))
                    for target in targets]
            self.assertEqual(sum(hits),1-row["variant"])
            self.assertEqual(hits[row["family"]],1-row["variant"])
            if row["context"]>=0:
                contexts.add((row["text"][:row["start"]],row["text"][row["after"]:],
                              row["tick"],row["voice"],row["rate"]))
        self.assertEqual(len(contexts),60)

    def test_calibration_excludes_true_template(self):
        values = np.ones((4,16,7,9))
        labels = np.arange(4)
        values[np.arange(4),labels] = -2
        values[:,14,2,3] = .7
        np.testing.assert_allclose(v.calibration_minima(values,labels),.7)

    def test_clip_only_out_of_range_correction(self):
        profile = np.array([-.5,.5,2.,2.,.7,.3,1.2])
        data = {key:np.ones((15,7,9)) for key in v.METHODS}
        data["predicted"] = profile
        actual = v.corrected(data,[0.,1.])
        np.testing.assert_allclose(actual[v.CLIPPED][0,:,0],[1.,.5,0.,0.,.3,.7,0.])
        np.testing.assert_array_equal(actual[v.BASE],1.)

    def test_separate_detection_location_and_identity(self):
        scans = np.ones((4,2,15,7,9))
        scans[:,0,1,0,4] = .2
        scans[0,0,0,0,4] = .1
        scans[1,0,1,3,3] = .1
        scans[2,1,2,4,0] = .2
        scans[2,1,3,4,0] = .3
        out = v.summarize(scans,np.ones(4,dtype=int),np.full(4,4),.5)
        self.assertEqual(out["target_accepted"],4)
        self.assertEqual(out["target_localized"],3)
        self.assertEqual(out["top_and_localized"],2)
        self.assertEqual(out["false_pages"],1)
        self.assertEqual(out["false_merged"],1)

    def test_acoustic_matching(self):
        rng = np.random.default_rng(42)
        pair = np.tile(rng.standard_normal(v.p.LONG+v.bench.PREFIX),(2,1))
        for c in v.CONDITIONS:
            x = v.mix(pair,c,8)
            np.testing.assert_allclose(x[0],x[1])
            np.testing.assert_allclose(np.sqrt((x*x).mean(1)),.03)


if __name__ == "__main__":
    unittest.main()
