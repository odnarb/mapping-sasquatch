"""Unit checks with synthetic audio. No purchased material required."""
import tempfile
import unittest
from pathlib import Path

import numpy as np
import vocal_scan as v
from vocal_agreement import compare as agreement
from vocal_patterns import compare, descriptors, screen


class ScanTest(unittest.TestCase):
    def test_distinct_onsets_and_missing_judgments(self):
        def marked(times, kind):
            return dict(voice="Yes", kind=kind, repeat="",
                        marks=[dict(start_s=t, unit="A") for t in times])
        result = agreement([(marked([.1, .15, .3], "Unsure"), marked([.1, .35], "Other"))])
        self.assertEqual(result["onsets"]["matches"], 2)
        self.assertAlmostEqual(result["onsets"]["f1"], .8)
        self.assertIsNone(result["voice"]["kappa"])
        self.assertEqual(result["kind"]["agreement"], 0)
        self.assertEqual(result["repeat"]["n"], 0)

    def test_single_source_can_have_octaves(self):
        t = np.arange(v.SR) / v.SR
        y = sum(.1*np.sin(2*np.pi*200*k*t) for k in (1, 2, 4))
        a = v.measure(y)
        np.testing.assert_allclose(a[:, 3], 200, atol=3)
        self.assertGreater(a[:, 5].mean(), .95)
        self.assertEqual(v.measure(np.sin(2*np.pi*200*t))[:, 5].sum(), 0)

    def test_silence(self):
        a = v.measure(np.zeros(v.SR))
        self.assertTrue(np.isfinite(a).all())
        self.assertFalse(a[:, 2:].any())
        self.assertIsNone(v.stats(a)["median_peak_hz"])

    def test_bursts_have_refractory_period(self):
        y = np.full(300, -65.)
        y[[30, 37, 100, 200]] = -1
        indices = np.flatnonzero(v.bursts(y))
        self.assertEqual(len(indices), 3)
        self.assertTrue(np.all(np.diff(indices) >= 9))

    def test_masks(self):
        times = np.array([0, 1, 2, 3, 4.0])
        x = np.zeros((5, 12, 1))
        t, _ = screen((times, x), [(1.2, 2.5)])
        self.assertEqual(list(t), [0, 3, 4])
        self.assertEqual(compare((t, x[:3]), (t[:0], x[:0]))["status"], "insufficient coverage")

    def test_sequence_controls(self):
        t = np.arange(v.SR*5) / v.SR
        y = np.sin(2*np.pi*(200*t+130*t*t))*(.5+.49*np.cos(2*np.pi*2*t))
        data = descriptors(y)
        result = compare(data, data)
        self.assertAlmostEqual(result["original_max"], 1., places=4)
        self.assertEqual(len(result["reordered_maxima"]), 23)

    def test_exclusions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for i, name in [(2, "10 911 Call.mp3"), (1, "06 Music.mp3"), (2, "05 Rapid-Fire Sequence.mp3")]:
                p = root / f"BigfootRecordings_Vol{i}" / name
                p.parent.mkdir(exist_ok=True)
                p.touch()
            self.assertEqual([k for k, _, _ in v.catalog(root)], ["v2_05_mp3"])
            with self.assertRaises(ValueError):
                v.run(root, root, ["../escape.mp3"])


if __name__ == "__main__":
    unittest.main()
