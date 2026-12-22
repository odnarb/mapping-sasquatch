import unittest

import numpy as np

import vocal_switch_phase as s


class DetectorPhase(unittest.TestCase):
    def test_origin_on_physical_clock_and_mask(self):
        rng = np.random.default_rng(821)
        audio = rng.normal(size=2*s.SR)*.0001
        for t in (.4,.75,1.34):
            i = round(t*s.SR)
            audio[i:i+320] += np.hanning(320)
        centers = rng.random((8,12))
        # Keep only a small physical region in the middle.
        probes = s.detect(audio,4,centers,2.,[(0,.5),(1.,2.)])
        self.assertTrue(probes)
        for e in probes:
            self.assertTrue(.6<=e["time"]<=.9)
            self.assertEqual((round(e["time"]*s.SR)-240)%s.HOP,64)
        with self.assertRaises(ValueError):
            s.detect(audio,10,centers,2.,[])

    def test_ambiguous_peak(self):
        a = [dict(time=.15,bin=0)]
        b = [dict(time=.14,bin=0),dict(time=.16,bin=1)]
        with self.assertRaises(ValueError):
            s.changes(a,b,.15)

    def test_lost_added_and_changed(self):
        a = [dict(time=.15,bin=0),dict(time=.25,bin=1)]
        b = [dict(time=.14,bin=1),dict(time=.35,bin=0)]
        d = s.changes(a,b,.15)
        self.assertEqual([d[k] for k in ("lost","added","changed")],[1,1,1])
        self.assertEqual(d["anchor"]["time"],.14)

    def test_table_pair_matches_independent_rank(self):
        x,y = [(2,3,4,0),(0,1,1,0)],[(4,2,3,1,0)]
        got = s.compare(s.audit.supports(x),s.audit.supports(y))
        expected = s.audit.evaluate(x,y)
        for k,v in got.items():
            self.assertEqual(v,expected[k])

    def test_separate_sign_and_rank(self):
        cells = [dict(tail=.0001,value=-.2),dict(tail=.01,value=.4)]
        r = s.describe(cells)
        self.assertEqual(r["positive"],1)
        self.assertEqual(r["under_original_first_cutoff"],1)
        self.assertEqual(r["positive_under_cutoff"],0)


if __name__=="__main__":
    unittest.main()
