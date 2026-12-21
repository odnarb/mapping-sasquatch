import unittest

from vocal_bfro import classify


class VocalLeadTests(unittest.TestCase):
    def test_project_audio_is_review_only(self):
        hit = classify({"follow_up": "Review of the audio shows gibberish."})
        self.assertEqual(hit["queue"], "review_capture")
        self.assertEqual(set(hit), {"queue", "section", "gap_chars"})

    def test_no_cross_field_pair_or_biography(self):
        record = {"observed": "We heard chatter.",
                  "follow_up": "Recorded a howl. About BFRO Investigator A: records voices."}
        self.assertEqual(classify(record)["queue"], "mention_only")
        self.assertIsNone(classify({"observed": "A howl on a digital voice recorder."}))

    def test_comparisons_are_not_new_events(self):
        for text in ["It matched the samurai chatter recordings on the BFRO website.",
                     "I tried to record the mumbling but it stopped.",
                     "The witness heard chatter like that recorded in the Sierra Nevada."]:
            with self.subTest(text=text):
                self.assertEqual(classify({"observed": text})["queue"], "comparison_or_failed")

    def test_separate_event_and_hearsay(self):
        report = {"follow_up": "The voices were too quiet to be recorded. "
                               "I managed to record something similar elsewhere."}
        self.assertEqual(classify(report)["queue"], "other_recording")
        archive = {"proposed": {"source_fields": {"other_stories": "They have recordings of chatter."}}}
        self.assertEqual(classify(archive)["queue"], "secondhand")

    def test_proximity(self):
        record = {"observed": "He heard whispering sounds. " + "noise " * 60 + "Audio of a dog."}
        self.assertEqual(classify(record)["queue"], "mention_only")


if __name__ == "__main__":
    unittest.main()
