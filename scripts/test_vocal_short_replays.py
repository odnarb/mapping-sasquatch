"""Synthetic checks of waveform search. No local recordings needed."""
import unittest

import numpy as np

import vocal_short_replays as s


class ShortReplay(unittest.TestCase):
    @staticmethod
    def signal():
        rng = np.random.default_rng(683)
        return .1*np.convolve(rng.normal(size=2*s.HALF), [1, 1, 1, .25], "same")

    def test_inverted_and_changed_speed(self):
        x = self.signal()
        y = np.random.default_rng(21).normal(0, .004, 3*s.SR)
        start = 14896
        speed = .9913
        t = (np.arange(len(y))-start)/speed+s.HALF
        y -= np.interp(t, np.arange(len(x)), x, left=0., right=0.)
        p = s.fast_candidates(s.templates(s.down(x))[None], s.down(y))[0]
        self.assertTrue(p)
        result = s.refine(x, y, p[0])
        self.assertTrue(result["verified"])
        self.assertLess(result["full_r"], -.9)
        self.assertAlmostEqual(result["speed"], speed, places=4)
        self.assertAlmostEqual(result["reference_center"], start/s.SR, places=4)

    def test_self_and_partial(self):
        x = self.signal()
        y = np.r_[np.zeros(s.SR), x, np.zeros(s.SR)]
        center = 1.4
        found = s.fast_candidates(s.templates(s.down(x))[None], s.down(y), [center])
        self.assertEqual(found, [[]])
        self.assertIsNone(s.refine(x, y, (1., .1, 1.)))
        cut = y.copy()
        cut[:s.SR+3000] = 0.
        self.assertFalse(s.refine(x, cut, (1., center, 1.))["coherent"])

    def test_boundary_and_null(self):
        rng = np.random.default_rng(121)
        block = 2048
        x = self.signal()
        bank = s.templates(s.down(x))[None]
        y = rng.normal(0, .003, 6400)
        p = block-2*s.HALF_CORE+1
        y[p+1:p+1+2*s.HALF_CORE] += s.down(x)[400:1200]
        result = s.fast_candidates(bank, y, chunk=block)[0]
        self.assertEqual(result[0][1], (p+1+s.HALF_CORE)/s.LOW)
        self.assertGreater(result[0][0], .99)
        self.assertEqual(s.fast_candidates(bank, np.zeros_like(y)), [[]])

    def test_pure_tone_lacks_high_frequency_confirmation(self):
        x = .2*np.cos(np.arange(2*s.HALF)*2*np.pi*260/s.SR)
        y = np.r_[np.zeros(s.SR), x, np.zeros(s.SR)]
        result = s.refine(x, y, (1., 1.4, 1.))
        self.assertFalse(result["verified"])

    def test_quiet_and_polarity(self):
        x = self.signal()
        self.assertAlmostEqual(s.corr(x, -.2*x+.01), -1.)
        self.assertEqual(s.corr(x, x*0), 0.)
        with self.assertRaises(ValueError):
            s.fast_candidates(np.empty((3, 2, 100)), x)


if __name__ == "__main__":
    unittest.main()
