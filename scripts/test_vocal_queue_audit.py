"""Review queue checks without private recordings or listener files."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import vocal_queue_audit as qa


class QueueAuditTests(unittest.TestCase):
    def test_touching_boundaries_and_partial_overlap(self):
        r = qa.audit_track([.4, 1.2, 2.0], 2.4, [(.8, .81)])
        self.assertEqual(r["edge"], 0)
        self.assertEqual(r["shares_samples"], 0)
        self.assertEqual([w["replay"] for w in r["windows"]], [False, True, False])

    def test_edge_and_replay_exclusions_counted_once(self):
        r = qa.audit_track([.3, 3.9], 4., [(0., .2)])
        self.assertEqual((r["edge"], r["replay"], r["passes_mask"]), (2, 1, 0))
        self.assertEqual(r["windows"][0]["start_s"], -.1)

    def test_transitive_groups_and_sorting(self):
        r = qa.audit_track([2.4, 1.8, 3.2, 1.1], 4., [])
        self.assertEqual([w["overlap_group"] for w in r["windows"]], [1, 1, 1, 2])
        self.assertEqual((r["shares_samples"], r["passes_mask"]), (3, 4))

    def test_input_validation(self):
        for values in [([.2, .2], 1., []), ([1.], 1., []), ([], 0., []),
                       ([float("nan")], 2., []), ([.2], 3., [(2., 1.)])]:
            with self.assertRaises(ValueError):
                qa.audit_track(*values)

    def test_masks_on_both_clocks(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            (root/"segments").mkdir()
            inputs = {
                "inventory.csv": "id,role,path\na,target,test.wav\nb,field,other.wav\n",
                "segments/summary.csv": "id,seconds\na,10\nb,9\n",
                "segments/shortlist.csv": "id,center_s\na,1\na,3\na,5\na,8\nb,2\n",
                "overlap.csv": "file_a,file_b,a_start_s,a_end_s,b_start_s,b_end_s\n"
                               "data/references/test.wav,data/references/other.wav,1.35,1.7,1.5,1.7\n",
                "selfcheck.csv": "id,a_start_s,a_end_s,b_start_s,b_end_s\na,2.5,2.7,5.2,5.7\n",
            }
            for path, text in inputs.items():
                (root/path).write_text(text, encoding="utf-8")
            result = qa.field(root)
            self.assertEqual(result["tracks"]["a"]["replay"], 3)
            self.assertEqual(result["tracks"]["b"]["replay"], 1)
            self.assertEqual(result["totals"]["passes_mask"], 1)

    def test_strict_queue_is_not_the_exploratory_spectral_detector(self):
        result = qa.controls()
        self.assertEqual(result["challenge_total"]["expected"], 720)
        self.assertEqual({k: v["hits"] for k, v in result["challenge_ms"].items()},
                         {"110": 3, "140": 44, "170": 219})
        for name in ("nonspeech_sweep", "nonspeech_knock"):
            self.assertEqual(result["development"][name]["hits"], 12)
        for name in ("none_silence", "none_white_noise"):
            self.assertEqual(result["development"][name]["retained"], 0)


if __name__ == "__main__":
    unittest.main()
