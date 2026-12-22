"""Synthetic cases for the broader offline speech-recording screen."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import vocal_bfro_recall as recall


class RecallTests(unittest.TestCase):
    def test_new_device_and_speech_terms(self):
        hit = recall.classify({"observed": "My phone picked up muttering."})
        self.assertEqual(hit["queue"], "direct_claim")
        self.assertEqual(hit["relation"], "same_clause")
        self.assertEqual(hit["speech"], "expanded")
        self.assertEqual(hit["media"], "device")
        self.assertIn("active", hit["evidence"])

    def test_control_claims_and_unrelated_clauses(self):
        hit = recall.classify({"follow_up": "Review of the audio shows gibberish."})
        self.assertEqual(hit["queue"], "direct_claim")
        hit = recall.classify({"follow_up": "I submitted the tape. I heard chatter."})
        self.assertEqual(hit["queue"], "same_section")
        self.assertIn("exchange", hit["evidence"])
        self.assertEqual(hit["relation"], "nearby")

    def test_retains_remote_and_cross_field_flags(self):
        obs = "There was muttering. " + "Quiet. " * 60 + "I sent the recording."
        hit = recall.classify({"observed": obs})
        self.assertEqual((hit["queue"], hit["relation"]), ("same_section", "distant"))
        self.assertGreater(hit["gap_chars"], 160)
        report = {"proposed": {"source_fields": {"other_witnesses": "We heard jabbering.",
                                                  "follow_up": "I received an audio file."}}}
        hit = recall.classify(report)
        self.assertEqual((hit["queue"], hit["relation"]), ("cross_section", "cross"))
        self.assertIsNone(hit["gap_chars"])
        self.assertEqual(hit["speech_section"], "other_witnesses")

    def test_possession_and_reference_are_not_capture(self):
        examples = [
            ("I brought a digital voice recorder and heard muttering.", "device_only"),
            ("They spoke in a foreign tongue. I had a camcorder.", "device_only"),
            ("I played a recording of samurai chatter.", "comparison"),
            ("They heard chatter on a website recording.", "comparison"),
            ("The chattering recording was lost.", "negative_or_planned"),
            ("I couldn’t record the chatter.", "negative_or_planned"),
            ("I tried to record the chatter.", "negative_or_planned"),
            ("I will send an audio recorder to check the chatter.", "negative_or_planned"),
            ("I recorded a howl. Later there was chatter.", "other_event"),
            ("I recorded the interview about the mumbling.", "other_event"),
        ]
        for text, expected in examples:
            with self.subTest(expected=expected, text=text):
                self.assertEqual(recall.classify({"observed": text})["queue"], expected)

    def test_hearsay_and_contradictory_evidence(self):
        self.assertEqual(recall.classify({"other_stories": "They recorded muttering."})["queue"],
                         "secondhand")
        record = {"observed": "We tried to record chatter but later I recorded muttering."}
        hit = recall.classify(record)
        self.assertEqual(hit["queue"], "direct_claim")
        self.assertIn("negative", hit["flags_elsewhere"])

    def test_no_bio_or_device_name_only(self):
        self.assertIsNone(recall.classify({"observed": "A digital voice recorder."}))
        self.assertIsNone(recall.classify({"follow_up": "Quiet. About BFRO Investigator. "
                                                        "I recorded gibberish."}))
        for text in ("For the record, I heard muttering.", "No chatter in recorded history."):
            self.assertEqual(recall.classify({"observed": text})["queue"], "speech_only")

    def test_scan_deduplicates_and_never_exports_text_or_file_names(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for i, file_name in enumerate(["MARKER.wav", "marker.wav", "marker.wav", "marker.wav"]):
                record = dict(id=i, observed=f"Chattering on {file_name}. I recorded muttering.",
                              other_stories="SecretToken", status="current" if i < 3 else "archived")
                (folder / f"{i}.json").write_text(json.dumps(record), encoding="utf8")
            (folder / "index.json").write_text("{}", encoding="utf8")
            result = recall.scan(folder)
            self.assertEqual((result["scanned"], result["skipped_noncurrent"]), (3, 1))
            self.assertEqual(result["paired_reports"], 3)
            self.assertEqual(len(result["leads"]), 3)
            self.assertEqual(result["explicit_refs"]["exact_shared"], [[1, 2]])
            self.assertEqual(result["explicit_refs"]["casefold_shared"],
                             [dict(form="filename", ids=[0, 1, 2])])
            payload = json.dumps(result).lower()
            for token in ("marker", "chattering", "secrettoken", "muttering"):
                self.assertNotIn(token, payload)

    def test_empty_directory_or_wrong_report_id(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with self.assertRaises(ValueError):
                recall.scan(folder)
            (folder / "2.json").write_text('{"id": 3}', encoding="utf8")
            with self.assertRaises(ValueError):
                recall.scan(folder)


if __name__ == "__main__":
    unittest.main()
