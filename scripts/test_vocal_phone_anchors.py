"""Synthetic invariants for the automatic vowel midpoint benchmark."""
import unittest

import numpy as np

import vocal_phone_anchors as a
import vocal_segments as segments


class PhoneAnchorTests(unittest.TestCase):
    def setUp(self):
        self.rng = np.random.default_rng(456)

    def test_phone_endpoints_and_interior_pauses(self):
        text = "#\n.1 125 pau\n.2 125 b\n.3 125 ae\n.5 125 ssil\n.7 125 er\n.8 125 pau\n"
        x = a.labels(text,.809)
        np.testing.assert_allclose(x["centers"],[.25,.6])
        self.assertEqual((x["first"],x["last"],x["count"]),(.1,.7,3))
        self.assertAlmostEqual(x["tail_s"],.009)

    def test_invalid_labels(self):
        for text in ("#\n.3 125 xx", "#\n.3 125 pau", "#\n.3 125 er\n.29 125 r",
                     "#\n.5 125 ax","#\n.2 125 ax","no header\n.3 125 ey"):
            with self.assertRaises(ValueError):
                a.labels(text,.31)

    def test_null_counter_matches_dynamic_program_including_ties(self):
        for _ in range(200):
            x,y = (np.sort(self.rng.integers(0,50,self.rng.integers(0,20))/100)
                   for _ in range(2))
            self.assertEqual(a.matches(x,y),a.score(x,y)["tp"])

    def test_detector_equivalence_to_existing_pipeline(self):
        t = np.arange(a.SR)/a.SR
        y = np.sin(2*np.pi*140*t)*(1+np.sin(2*np.pi*5*t))
        found = a.detect(y)
        events,counts = segments.analyze(y)
        self.assertEqual(found["energy"],[r["center_s"] for r in events if r["band"]=="mid"])
        self.assertEqual(found["spectral60"],counts["spectral"])
        self.assertEqual(found["spectral40"],counts["spectral40"])

    def test_controls_preserve_counts_active_interval_and_cycle(self):
        current = dict(centers=np.array([.22,.35,.66]), first=.2,last=.7)
        other = dict(centers=np.array([.30,.66,.95]), first=.1,last=1.1)
        shifted,donor,uniform = a.timing_controls(current,[other],12)
        self.assertEqual(len(shifted),199)
        np.testing.assert_allclose(donor,[[.30,.48,.625]])
        for row in shifted:
            self.assertEqual(len(row),3)
            self.assertTrue(.2<=row[0]<=row[-1]<.7)
            np.testing.assert_allclose(np.sort(np.diff(row+[row[0]+.5])),[.06,.13,.31])
        self.assertEqual(len(uniform),3)

    def test_noise_levels_and_odd_length(self):
        x = self.rng.normal(size=16001)
        self.assertIs(a.scenario(x,"original",3),x)
        white = a.scenario(x,"white12",3)
        self.assertAlmostEqual(20*np.log10(np.linalg.norm(x)/np.linalg.norm(white-x)),12)
        pink = a.scenario(x,"room_pink6",3)
        self.assertEqual(pink.shape,x.shape)
        np.testing.assert_array_equal(pink,a.scenario(x,"room_pink6",3))

    def test_pool_counts_before_ratios(self):
        observed = [a.score([.3],[.3]),a.score([.3,.5,.7],[])]
        pooled = a.totals(observed)
        self.assertEqual(pooled["precision"],1.)
        self.assertEqual(pooled["recall"],.25)
        self.assertEqual(pooled["f1"],.4)


if __name__ == "__main__":
    unittest.main()
