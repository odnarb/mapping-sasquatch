"""Timing diagnostics on synthetic tables and intervals only."""
from itertools import combinations_with_replacement
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

import vocal_null_timing as nt
from vocal_segment_controls import score


class NullTiming(unittest.TestCase):
    def test_greedy_cardinality_matches_dynamic_program(self):
        series = [v for n in range(4)
                  for v in combinations_with_replacement([0, 25_000, 50_000, 50_001, 100_000], n)]
        for a in series:
            for b in series:
                reference = score(np.asarray(a)/nt.SECOND, np.asarray(b)/nt.SECOND)
                self.assertEqual(nt.hits(a, b), reference["tp"])

    def test_union_clipping_and_tolerance(self):
        self.assertEqual(nt.coverage([]), 0)
        self.assertAlmostEqual(nt.coverage([0, 25_000, nt.DURATION-5_000]), 130/4000)
        self.assertEqual(nt.hits([50_000], [100_000]), 1)
        self.assertEqual(nt.hits([50_000], [100_001]), 0)
        self.assertEqual(nt.hits([50_000, 50_000], [100_000]), 1)

    def test_rotation_within_blocks_not_between_clips(self):
        pairs = [([510_000, 3_510_000], [470_000, 3_470_000]), ([3_910_000], [3_990_000])]
        for block in nt.BLOCKS:
            actual = nt.rotation_counts(pairs, block)
            self.assertEqual(len(actual), block//nt.STEP)
            for i in (0, 1, 50, 190, 499):
                expected = 0
                for left, right in pairs:
                    shifted = sorted((v//block)*block + ((v % block + i*nt.STEP) % block)
                                     for v in right)
                    expected += nt.hits(left, shifted)
                self.assertEqual(actual[i], expected)
        self.assertEqual(nt.rotation_counts([([1_000], [3_999_000])], nt.DURATION)[0], 0)
        with self.assertRaises(ValueError):
            nt.rotation_counts(pairs, 0)

    def test_defined_denominators_and_exclusions(self):
        self.assertIsNone(nt.endpoint([])["f1"])
        self.assertEqual(nt.endpoint([([], [500])])["f1"], 0)
        self.assertEqual(nt.endpoint([([500], []), ([], [500])])["matched"], 0)
        for invalid in (-1, nt.DURATION):
            with self.assertRaises(ValueError):
                nt.endpoint([([invalid], [])])
        for invalid in (float("nan"), -1, float("inf")):
            with self.assertRaises(ValueError):
                nt.us(invalid)
        with self.assertRaises(ValueError):
            nt.token("synthetic", "0", 0, 2)

    def test_first_exposures_and_interior_marks_only(self):
        key = ("synthetic", "0", "0", "4")
        marks = [dict(start_s=lo, end_s=hi, unit=u) for lo, hi, u in
                 [(0, .1, "A"), (.1, .5, "?"), (.6, .7, "B"), (.9, 4, "A")]]
        answer = dict(marks=marks, voice="Unsure", kind="Unsure", repeat="Unsure")
        keep = {nt.token(*key)}
        result, stats = nt.annotated({key: answer}, keep)
        self.assertEqual(result[nt.token(*key)], [(600_000, 700_000)])
        self.assertEqual(stats["clipped_marks"], 2)
        self.assertEqual(stats["uncertain_marks"], 1)
        self.assertEqual(nt.annotated({key: dict(answer, marks=[])}, keep)[0], {})
        self.assertEqual(nt.annotated({key: dict(answer, voice="")}, keep)[0], {})
        with self.assertRaises(ValueError):
            nt.annotated({key: answer, ("synthetic", 0, 0., 4.): answer}, keep)

    def test_phase_controls(self):
        reports = nt.controls()
        self.assertEqual(reports["jitter_20ms"]["f1"], 1)
        self.assertLess(reports["independent"]["f1"], .4)
        self.assertEqual(reports["offset_clock"]["rotation_4000ms"]["mean_f1"], 1)
        burst = reports["shared_activity"]
        self.assertLess(burst["rotation_4000ms"]["mean_f1"], .15)
        self.assertGreater(burst["rotation_500ms"]["mean_f1"], .4)

    def test_selection_and_endpoints_on_synthetic_tables(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder/"segments").mkdir()
            files = {
                "inventory.csv": "path,id,selected_channel,seconds\na.wav,a,0,24\n",
                "listening.csv": "path,id,channel,start_s,end_s\n"
                                 "a.wav,a_0,0,0,4\na.wav,a_1,0,3,7\na.wav,a_2,0,8,12\n"
                                 "a.wav,match_1,0,12,16\na.wav,a_3,0,16,20\n",
                "segments/events.csv": "id,band,start_s,end_s\na,mid,1,1.1\na,high_only,3,3.2\n"
                                       "a,mid,3.8,4.2\na,mid,19.5,20\n",
                "overlap.csv": "file_a,file_b,a_start_s,a_end_s,b_start_s,b_end_s\n"
                               "data/references/a.wav,other,11.999,12,0,.001\n",
                "selfcheck.csv": "id,a_start_s,a_end_s,b_start_s,b_end_s\n",
            }
            for key, value in files.items():
                (folder/key).write_text(value, encoding="utf-8")
            trial = ("a.wav", "0", "0", "4")

            def synthetic(lo):
                return {trial: dict(voice="Yes", kind="Other", repeat="No",
                                    marks=[dict(start_s=lo, end_s=1.4, unit="A")])}

            with patch.object(nt, "controls", return_value={}), \
                    patch.object(nt.vocal_agreement, "read") as read:
                report = nt.run(folder)
                read.assert_not_called()
                self.assertEqual(report["known_replay"], 1)
                self.assertEqual(report["primary"]["windows"], 2)
                self.assertEqual(report["primary"]["full_cores"], 1)
                self.assertEqual(report["including_selected"]["windows"], 3)
                read.side_effect = [(synthetic(1), [{}]), (synthetic(1.03), [])]
                result = nt.run(folder, ("mock1", "mock2"), "mock")
                self.assertEqual(result["review_1"]["eligibility"]["repeats_ignored"], 1)
                self.assertEqual(result["review_1"]["versus_machine"]["onsets"]["f1"], 1)
                self.assertEqual(result["review_1"]["versus_machine"]["offsets"]["f1"], 0)
                self.assertEqual(result["between_reviewers"]["offsets"]["f1"], 1)
                self.assertNotIn("a.wav", json.dumps(result, allow_nan=False))
                read.side_effect = [(synthetic(1), []), (synthetic(1), [])]
                with self.assertRaises(ValueError):
                    nt.run(folder, ("mock1", "mock1"), "mock")


if __name__ == "__main__":
    unittest.main()
