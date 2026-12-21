"""Check synthetic stimuli and timing scores independently of a detector."""

import json
import unittest

import numpy as np

from vocal_segment_controls import SR, fixtures, score


class TimingControls(unittest.TestCase):
    def test_repeatable_audio_and_valid_centers(self):
        self.assertEqual(SR, 16000)
        cases = list(fixtures())
        self.assertEqual(len(cases), 13)
        self.assertEqual(len(set(name for name, _, _ in cases)), len(cases))
        for (name, y, centers), (other, y2, centers2) in zip(cases, fixtures(), strict=True):
            with self.subTest(condition=name):
                self.assertEqual(other, name)
                np.testing.assert_array_equal(y, y2)
                np.testing.assert_array_equal(centers, centers2)
                self.assertEqual(y.ndim, 1)
                self.assertEqual(y.dtype.kind, "f")
                self.assertLessEqual(np.max(np.abs(y)), 1.)
                self.assertTrue(np.all((centers > 0) & (centers < y.size / SR)))
                self.assertTrue(np.all(np.diff(centers) > .1))
                self.assertEqual(len(centers), 0 if name.startswith("none_") else 12)
                for c in centers:
                    k = round(c * SR)
                    self.assertGreater(np.linalg.norm(y[k - 80:k + 81]), .01)

    def test_paired_signals_tempos_and_whole_clip_snr(self):
        cases = {name: (y, c) for name, y, c in fixtures()}
        for tempo, interval in (("slow", .32), ("medium", .20), ("fast", .125)):
            dry, centers = cases[f"voiced_{tempo}_clean"]
            self.assertTrue(np.all(np.abs(np.diff(centers) / interval - 1.) < .08))
            for db in (18, 6):
                noisy, truth = cases[f"voiced_{tempo}_{db}db"]
                np.testing.assert_array_equal(truth, centers)
                snr = 20 * np.log10(np.linalg.norm(dry) / np.linalg.norm(noisy - dry))
                self.assertAlmostEqual(snr, db)
        self.assertTrue(np.all(np.diff(cases["voiced_fast_clean"][1]) < .24))
        self.assertTrue(np.all(np.diff(cases["voiced_slow_clean"][1]) > .24))
        self.assertEqual(np.count_nonzero(cases["none_silence"][0]), 0)
        self.assertGreater(np.std(cases["none_white_noise"][0]), .01)
        self.assertIn("nonspeech_sweep", cases)
        self.assertIn("nonspeech_knock", cases)

    def test_inclusive_tolerance_duplicate_and_out_of_range(self):
        result = score([2, 1, 3], [3.0501, 1.05, 1.05, 1.95])
        self.assertEqual(result["matches"], [[1., 1.05], [2., 1.95]])
        self.assertEqual((result["tp"], result["fp"], result["fn"]), (2, 2, 1))
        self.assertEqual(result["precision"], .5)
        self.assertEqual(result["recall"], 2 / 3)
        self.assertEqual(result["f1"], 4 / 7)
        self.assertAlmostEqual(result["median_abs_error_ms"], 50.)

    def test_maximum_count_before_lowest_absolute_error(self):
        # Matching the closest pair first would leave only one match.
        result = score([.10, .16], [.06, .11])
        self.assertEqual(result["matches"], [[.10, .06], [.16, .11]])
        result = score([.1, .16], [.06, .11, .15])
        self.assertEqual(result["matches"], [[.1, .11], [.16, .15]])
        self.assertAlmostEqual(result["median_abs_error_ms"], 10.)
        self.assertEqual(score([.1, .12], [.11])["tp"], 1)

    def test_empty_cases_and_invalid_times(self):
        for truth, detections, expected in [
            ([], [], (None, None, None)),
            ([1.], [], (None, 0., 0.)),
            ([], [1.], (0., None, 0.)),
        ]:
            result = score(truth, detections)
            self.assertEqual((result["precision"], result["recall"], result["f1"]), expected)
            self.assertIsNone(result["median_abs_error_ms"])
            json.dumps(result, allow_nan=False)
        for invalid in ([-1], [np.nan], [np.inf], [[1.]]):
            with self.assertRaises(ValueError):
                score(invalid, [])
            with self.assertRaises(ValueError):
                score([], invalid)
        for invalid in (-.1, np.nan, np.inf):
            with self.assertRaises(ValueError):
                score([], [], invalid)


if __name__ == "__main__":
    unittest.main()
