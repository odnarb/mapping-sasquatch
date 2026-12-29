"""Small fixtures for the text-preservation audit's interpretation boundaries."""
import unittest

from audit_bobbie_coverage import grams, missing_runs, token_mask, tokens


class CoverageTests(unittest.TestCase):
    def test_layout_normalization_keeps_equivalent_source_words(self):
        self.assertEqual(tokens("A con-\nversation about ﬁve tracks."), tokens("a conversation about five tracks"))

    def test_partial_passage_is_not_full_page_coverage(self):
        source = tokens("one two three four five six seven eight nine ten")
        mask = token_mask(source, set(grams(tokens("three four five six seven"), 5)), 5)
        self.assertEqual(sum(mask), 5)
        self.assertEqual(list(mask), [0, 0, 1, 1, 1, 1, 1, 0, 0, 0])

    def test_overlapping_matches_count_each_source_word_once(self):
        source = tokens("one two three four five six seven eight")
        self.assertEqual(sum(token_mask(source, set(grams(source, 5)), 5)), 8)

    def test_unmatched_tail_is_retained_for_review(self):
        words = [str(i) for i in range(40)]
        runs = missing_runs(words, bytearray([1] * 10 + [0] * 30))
        self.assertEqual([(r["token_start"], r["token_end_exclusive"]) for r in runs], [(10, 40)])

    def test_short_unmatched_layout_artifacts_are_not_long_gap_candidates(self):
        self.assertEqual(missing_runs(["footer"] * 24, bytearray(24)), [])

    def test_repeated_text_cannot_establish_incident_count(self):
        reference = set(grams(tokens("the witness saw a figure near the river"), 5))
        source = tokens("the witness saw a figure near the river " * 2)
        self.assertEqual(sum(token_mask(source, reference, 5)), len(source))
        # This intentionally demonstrates why text match must not be called event recall.


if __name__ == "__main__":
    unittest.main()
