"""Boundary and provenance checks for the reviewed source-account builder."""
import copy
import unittest

from build_bobbie_accounts import expand_span, subtract_intervals, metadata_check, group_retellings
from bobbie_readable_text import ReadableText, compact


class AccountBuilderTests(unittest.TestCase):
    def setUp(self):
        self.units = [
            {"id": "p1-0001-001", "part": "part1", "kind": "text", "text": "First case. Second case."},
            {"id": "p1-0001-img01", "part": "part1", "kind": "image", "text": None},
            {"id": "p1-0002-001", "part": "part1", "kind": "text", "text": "The continuation."},
            {"id": "p2-0001-001", "part": "part2", "kind": "text", "text": "Another book."},
        ]
        self.order = {u["id"]: i for i, u in enumerate(self.units)}
        self.unit_map = {u["id"]: u for u in self.units}

    def test_character_boundaries_separate_same_paragraph(self):
        first = expand_span({"start": "p1-0001-001", "end_char": 11}, self.units, self.order)
        second = expand_span({"start": "p1-0001-001", "start_char": 12}, self.units, self.order)
        self.assertEqual(self.units[0]["text"][first[0][1]:first[0][2]], "First case.")
        self.assertEqual(self.units[0]["text"][second[0][1]:second[0][2]], "Second case.")
        self.assertEqual(list(subtract_intervals(0, 24, [first[0][1:], second[0][1:]])), [(11, 12)])

    def test_multipage_account_preserves_intervening_image(self):
        span = expand_span({"start": "p1-0001-001", "end": "p1-0002-001", "start_char": 12, "end_char": 3}, self.units, self.order)
        self.assertEqual(span, [("p1-0001-001", 12, 24), ("p1-0001-img01", 0, 1), ("p1-0002-001", 0, 3)])

    def test_cross_book_reversed_and_out_of_bounds_fail(self):
        invalid = [
            {"start": "p1-0001-001", "end": "p2-0001-001"},
            {"start": "p1-0002-001", "end": "p1-0001-001"},
            {"start": "p1-0001-001", "end_char": 25},
            {"start": "p1-0001-001", "start_char": 13, "end_char": 12},
        ]
        for span in invalid:
            with self.subTest(span=span), self.assertRaises(ValueError):
                expand_span(span, self.units, self.order)

    def test_context_excludes_assigned_account_fragments(self):
        self.assertEqual(list(subtract_intervals(0, 30, [(10, 15), (12, 20), (25, 40)])), [(0, 10), (20, 25)])
        self.assertEqual(list(subtract_intervals(0, 30, [(0, 30)])), [])

    def account(self):
        return {"key": "test", "event_date": {"text": None, "year": None, "month": None, "day": None,
                "year_end": None, "precision": "unknown", "qualifier": None, "evidence": []},
                "location": {"text": None, "country": None, "state_province": None, "county": None,
                             "locality": None, "evidence": []}, "other_dates": []}

    def test_unknown_metadata_is_valid_but_unsourced_values_fail(self):
        account = self.account()
        metadata_check(account, self.unit_map, "part1")
        for key, field, value in (("event_date", "year", 1980), ("location", "country", "Canada")):
            bad = copy.deepcopy(account)
            bad[key][field] = value
            with self.assertRaisesRegex(ValueError, "Unsourced"):
                metadata_check(bad, self.unit_map, "part1")

    def test_quote_must_match_correct_document(self):
        account = self.account()
        for unit, quote in (("p1-0001-001", "invented quotation"), ("p2-0001-001", "Another book.")):
            account["location"]["evidence"] = [{"unit": unit, "quote": quote}]
            with self.assertRaises(ValueError):
                metadata_check(account, self.unit_map, "part1")

    def test_image_metadata_requires_explicit_reviewed_transcription(self):
        account = self.account()
        account["other_dates"] = [{"role": "publication", "text": "January 1980", "evidence": [
            {"unit": "p1-0001-img01", "quote": "January 1980", "medium": "image_transcription"}]}]
        with self.assertRaises(ValueError):
            metadata_check(account, self.unit_map, "part1")
        self.unit_map["p1-0001-img01"]["reviewed_transcription"] = "Newspaper, January 1980"
        metadata_check(account, self.unit_map, "part1")

    def test_impossible_calendar_dates_and_reversed_range_fail(self):
        account = self.account()
        account["event_date"].update(text="Source chronology", year=1981, month=2, day=29,
                                      evidence=[{"unit": "p1-0001-001", "quote": "First case."}])
        with self.assertRaises(ValueError):
            metadata_check(account, self.unit_map, "part1")
        account["event_date"].update(day=None, month=None, year_end=1980)
        with self.assertRaisesRegex(ValueError, "Reversed"):
            metadata_check(account, self.unit_map, "part1")

    def test_report_date_cannot_be_given_event_role(self):
        account = self.account()
        account["other_dates"] = [{"role": "event", "text": "1980", "evidence": [{"unit": "p1-0001-001", "quote": "First case."}]}]
        with self.assertRaisesRegex(ValueError, "Unknown date role"):
            metadata_check(account, self.unit_map, "part1")

    def test_group_only_confirmed_retellings_and_preserve_all_members(self):
        accounts = [
            {"id": "a", "related_accounts": [{"id": "b", "relationship": "same_account_retelling"}]},
            {"id": "b", "related_accounts": [{"id": "c", "relationship": "possibly_related"}]},
            {"id": "c", "related_accounts": []},
        ]
        self.assertEqual([g["member_ids"] for g in group_retellings(accounts)], [["a", "b"], ["c"]])
        self.assertEqual(accounts[0]["account_group_id"], accounts[1]["account_group_id"])
        self.assertNotEqual(accounts[0]["account_group_id"], accounts[2]["account_group_id"])


class ReadableSourceTests(unittest.TestCase):
    def reader(self, layout, ordinary, page=9):
        reader = ReadableText.__new__(ReadableText)
        reader.units = {"u": {"id": "u", "text": layout, "part": "part1", "page": page}}
        reader.last = {("part1", page): "u"}
        reader.cache = {}
        packed, positions = compact(ordinary)
        reader.pages = {("part1", page): (ordinary, packed, positions)}
        return reader

    def test_artificial_letter_spacing_and_folio_removed_by_source_alignment(self):
        reader = self.reader("K a m c h a t k a in the late 1 9 8 0 s. 9", "9\nKamchatka in the late 1980s.")
        text, provenance = reader.fragment("u", 0, len(reader.units["u"]["text"]))
        self.assertEqual(text, "Kamchatka in the late 1980s.")
        self.assertTrue(provenance["margin_folio_removed"])

    def test_real_number_at_end_is_preserved(self):
        reader = self.reader("They went to mile 9", "9\nThey went to mile 9")
        text, provenance = reader.fragment("u", 0, 19)
        self.assertEqual(text, "They went to mile 9")
        self.assertFalse(provenance["margin_folio_removed"])

    def test_folio_joined_to_word_is_removed_only_with_matching_source(self):
        reader = self.reader("a turkey9", "9\na turkey")
        text, provenance = reader.fragment("u", 0, 9)
        self.assertEqual(text, "a turkey")
        self.assertTrue(provenance["margin_folio_removed"])

    def test_subparagraph_character_offsets_use_corresponding_ordinary_text(self):
        layout = "F i r s t. S e c o n d."
        reader = self.reader(layout, "First. Second.")
        text, _ = reader.fragment("u", layout.index("S"), len(layout))
        self.assertEqual(text, "Second.")

    def test_ambiguous_or_changed_wording_keeps_reviewed_layout(self):
        for layout, ordinary in (("A story.", "A story. A story."), ("A storie.", "A story.")):
            reader = self.reader(layout, ordinary)
            text, provenance = reader.fragment("u", 0, len(layout))
            self.assertEqual(text, layout)
            self.assertEqual(provenance["method"], "layout_text")


if __name__ == "__main__":
    unittest.main()
