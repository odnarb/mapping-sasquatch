"""Tests for transfer geometry and accounting, without recorded media."""
import unittest

import numpy as np

import vocal_phrase_transfer as transfer


class TransferTests(unittest.TestCase):
    def setUp(self):
        self.rng = np.random.default_rng(193)
        self.selection = dict(
            selection={name: {"cutoff": .5} for name in transfer.METHODS},
            models={name: dict(intercept=0., coefficients=[0.]*5)
                    for name in ("adjusted_broad_rank_contrast",
                                 "adjusted_bag_broad_rank_contrast", "nuisance_only")})

    def test_mirror_same_raw_windows_and_cover_all_starts(self):
        for ticks in range(16, 80):
            y = np.arange(ticks*transfer.HOP)
            starts = transfer.grid(len(y))
            reverse = transfer.grid(len(y), True)
            np.testing.assert_array_equal(ticks-16-reverse[::-1], starts)
            scanned = {j for i in starts for j in range(i, i+9)}
            self.assertEqual(scanned, set(range(ticks-7)))
            for start, end in zip(starts, reverse[::-1]):
                a = y[start*transfer.HOP:start*transfer.HOP+transfer.LENGTH]
                b = y[::-1][end*transfer.HOP:end*transfer.HOP+transfer.LENGTH]
                np.testing.assert_array_equal(a, b[::-1])
        with self.assertRaises(ValueError):
            transfer.grid(transfer.LENGTH-1)

    def test_short_speech_gets_real_trailing_context(self):
        y = np.zeros(2*transfer.vp.SR)
        y[:transfer.vp.SR] = self.rng.standard_normal(transfer.vp.SR)
        y[transfer.vp.SR:] = 1e-6
        span, onset, active = transfer.extent(y, True)
        self.assertEqual(len(span), transfer.LENGTH)
        self.assertEqual(onset, 0)
        self.assertLess(active, len(span))
        self.assertEqual(span[-1], 1e-6)
        with self.assertRaises(ValueError):
            transfer.extent(y[:transfer.vp.SR], True)

    def test_touching_detections_merge_once_per_span(self):
        self.assertEqual(transfer.merge([]), 0)
        self.assertEqual(transfer.merge([0, 0, 8, 16, 25]), 2)
        x = np.ones((3, 9))
        x[0, 8] = x[1, 0] = .25
        x[2, 2] = .35
        result = transfer.decisions(x, np.array([0, 8, 16]), .5)
        self.assertEqual(result["accepted_starts"], [8, 18])
        self.assertEqual(result["merged"], 2)
        self.assertEqual(result["accepted_crops"], 3)
        self.assertEqual(result["best_tick"], 8)
        x[2, 2] = .25
        self.assertIsNone(transfer.decisions(x, np.array([0,8,16]), .5)["best_tick"])

    def test_silent_page_abstains_without_normalizing_silence(self):
        panel = transfer.measure(np.zeros(5*transfer.vp.SR), {}, self.selection)
        self.assertEqual(panel["crops"], panel["abstained"])
        self.assertFalse(any(v["anywhere"] for v in panel["methods"].values()))

    def test_singleton_score_independent_of_other_clips(self):
        gallery = self.rng.normal(size=(3, transfer.LENGTH))
        anchors = transfer.references(gallery)
        original = transfer.bench.windows(transfer.bench.normalize(gallery))
        for k in transfer.bench.FEATURES:
            np.testing.assert_allclose(anchors[k][:, 4], original[k][:, 0])
        clips = self.rng.normal(size=(5, transfer.LENGTH))
        one = transfer.scores(clips[:1], anchors, self.selection)
        many = transfer.scores(clips, anchors, self.selection)
        for k in transfer.METHODS:
            self.assertEqual(len(one[k]), 1)
            np.testing.assert_allclose(one[k][0], many[k][0], atol=1e-10)

    def test_print_sensitivity_swaps_previous_disputed_pages(self):
        rows = [dict(cohort="opening" if i in transfer.absence.CALIBRATE else "later",
                     key=f"0002/{i:02d}") for i in
                transfer.absence.CALIBRATE+transfer.absence.LATER]
        cohorts = transfer.groups(rows)
        original = {r["key"] for r in cohorts["later"]}
        printed = {r["key"] for r in cohorts["later_print"]}
        self.assertEqual(original ^ printed, {"0002/13", "0002/15"})


if __name__ == "__main__":
    unittest.main()
