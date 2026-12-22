import unittest
import numpy as np

from vocal_octave_audit import ac_candidates, choose, clip, octave, N, SR


class OctaveTest(unittest.TestCase):
    def test_signal(self):
        y = np.sin(np.arange(N)*2*np.pi*250/SR)
        self.assertEqual(choose(ac_candidates(y)),250)
        self.assertIsNone(choose(ac_candidates(np.zeros(N))))

    def test_threshold(self):
        peaks = {32:.83,64:.93}
        self.assertEqual(choose(peaks,.90),250)
        self.assertEqual(choose(peaks,.85),500)
        self.assertTrue(octave(500,250))
        self.assertFalse(octave(500,None))
        self.assertFalse(octave(250,250))

    def test_edges(self):
        with self.assertRaises(ValueError):
            clip(np.ones(SR),.001)
        with self.assertRaises(ValueError):
            clip(np.ones(SR),1.)
