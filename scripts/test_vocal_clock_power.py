import unittest

import numpy as np

from vocal_clock_power import place, localize, stimulus, CONDITIONS, SR
from vocal_clock_search import TRAIN, TEST


class ClockPowerTests(unittest.TestCase):
    def test_short_clock(self):
        times = dict(whistle=[1,2],burst1=[5,6,8],burst2=[11,14,17],
                     burst3=[21,23,26],observer=[28,29],tail=[30,33,36])
        times = {k:np.array(v,dtype=float) for k,v in times.items()}
        c = np.zeros(2010)
        for k in TRAIN+TEST:
            c[71+((times[k]-1)*50).astype(int)] = 1.
        a = localize(c,times,.9,np.array([.725,18.225]))
        self.assertTrue(a["recovered"])
        self.assertEqual(a["fit_rate"],.5)
        self.assertFalse(localize(c,times,1.,np.array([.725,18.225]))["recovered"])

    def test_overlay(self):
        y = np.ones(64)
        w = place(np.zeros(SR),[.2,.2],[y,y],[.8,.2])
        np.testing.assert_array_equal(w[int(.2*SR):int(.2*SR)+64], y)
        with self.assertRaises(ValueError):
            place(y,[-1],[y],[1])

    def test_pair_conditions(self):
        voices = [[np.ones(120)*v] for v in [.1,.01]]
        rows = list(stimulus(voices,dict(a=np.array([1.,1.9,2.8])),4,1.))
        self.assertEqual(tuple(r[0] for r in rows),CONDITIONS)
        self.assertTrue(all(np.array_equal(r[2],rows[0][2]) for r in rows))
