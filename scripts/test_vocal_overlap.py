"""Run via python -m unittest discover -s scripts -p test_vocal_overlap.py"""
from pathlib import Path
import tempfile
import unittest

import numpy as np

import vocal_overlap as v


class OverlapTests(unittest.TestCase):
    def setUp(self):
        self.rng = np.random.default_rng(239)
        self.x = self.rng.normal(0, .1, v.RATE * 10).astype("f")

    def test_excerpt_in_longer_release_with_gain_noise_and_polarity(self):
        start = 12731
        cut = self.x[start:start+5*v.RATE]
        other = -.4 * cut + self.rng.normal(0, .001, len(cut))
        matches = list(v.matches([self.x, other]))
        self.assertEqual(len(matches), 1)
        a, b, begin, end, j, k, r, _, _, method = matches[0]
        self.assertEqual((a, b, j, k, method), (0, 1, 0, 5, "fixed"))
        self.assertAlmostEqual(begin, start/v.RATE)
        self.assertAlmostEqual(end, begin+5)
        self.assertLess(r, -.99)

    def test_speed_fit_on_independently_resampled_window(self):
        source = np.convolve(self.x, [1., 2., 1.])
        index = np.arange(len(source))
        ratio = 1.003
        changed = np.interp((index-440)/ratio, index, source)
        row = v.drift(source, changed, v.RATE, 440)
        self.assertIsNotNone(row)
        self.assertAlmostEqual(row[6], ratio, places=4)
        self.assertAlmostEqual(row[2], ratio + 440/v.RATE, places=3)
        self.assertGreater(row[4], .95)

    def test_silence_unrelated_and_short_snippets_rejected(self):
        z = np.zeros_like(self.x)
        other = self.rng.normal(0, .1, len(self.x))
        other[0:2*v.RATE] = self.x[0:2*v.RATE]
        self.assertEqual(list(v.matches([self.x, z, other, z])), [])
        self.assertEqual(list(v.runs(z, z, 0)), [])

    def test_inventory(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            volume = root / "BigfootRecordings_Vol2"
            volume.mkdir()
            keep = [volume/"05 Rapid-Fire Sequence.mp3", root/"sierra_samurai2.mp3"]
            for p in keep + [volume/"10 911 Call.mp3", root/"other.mp3", volume/"readme.txt"]:
                p.touch()
            self.assertEqual(v.recordings(root), keep)

    def test_overlapping_fits_do_not_add_evidence_twice(self):
        rows = [(0, 1, 4, 8, 1, 5), (0, 1, 5, 9, 2, 6),
                (0, 2, 3, 7, 8, 12), (0, 2, 6, 7, 20, 21)]
        self.assertEqual(v.coverage(rows), {0: 6, 1: 5, 2: 5})


if __name__ == "__main__":
    unittest.main()
