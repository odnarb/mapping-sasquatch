"""Offline structural audit of the inherited Bobbie Short extraction.

This does not repair the catalog or assert that a text chunk is one incident.
Source-page text is used only to check concrete evidence excerpts; page-level
corpus coverage is handled separately.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import date
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "data/Bobbie-Short-sightings-catalog.json"
PAGES = ROOT / "data/analysis/bobbie-short-audit/source-text"
OUTPUT = ROOT / "research/bobbie-short-structure-audit.json"
MONTHS = {name: number for number, name in enumerate(
    "January February March April May June July August September October November December".split(), 1)}
EXPECTED_KEYS = {"id", "source", "date", "location", "witness", "behaviors", "physical_description", "evidence", "narrative", "summary"}


def tokens(text):
    return re.findall(r"[a-z0-9]+", text.casefold())


def normalized(text):
    return " ".join(tokens(text))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def nested_types(value, prefix="", result=None):
    result = result if result is not None else defaultdict(Counter)
    if prefix:
        result[prefix][type(value).__name__] += 1
    if isinstance(value, dict):
        for key, child in value.items():
            nested_types(child, prefix + "." + key if prefix else key, result)
    elif isinstance(value, list):
        for child in value:
            nested_types(child, prefix + "[]", result)
    return result


def shadows(text, longer, shorter):
    """A listed name occurs only inside the longer administrative name."""
    def pattern(name):
        return r"\b" + r"\s+".join(map(re.escape, name.split())) + r"\b"
    if not re.search(pattern(longer), text, re.I):
        return False
    without_longer = re.sub(pattern(longer), " ", text, flags=re.I)
    return not re.search(pattern(shorter), without_longer, re.I)


def date_errors(value):
    errors = []
    year = value.get("year")
    if type(year) is not int or not 1 <= year <= 9999:
        errors.append("invalid_year")
    month = value.get("month")
    day = value.get("day")
    if month is not None and month not in MONTHS:
        errors.append("invalid_month")
    if day is not None:
        if type(day) is not int or month not in MONTHS or "invalid_year" in errors:
            errors.append("invalid_day_or_missing_month")
        else:
            try:
                date(year, MONTHS[month], day)
            except ValueError:
                errors.append("invalid_calendar_date")
    return errors


def textual_overlap(rows):
    """Reproducible 5-token shingle screen, not an incident deduplicator."""
    sets, inverted, exact = [], defaultdict(list), defaultdict(list)
    for index, row in enumerate(rows):
        words = tokens(row["narrative"])
        exact[" ".join(words)].append(row["id"])
        shingles = {tuple(words[pos:pos + 5]) for pos in range(len(words) - 4)}
        sets.append(shingles)
        for shingle in shingles:
            inverted[shingle].append(index)
    shared = Counter()
    # Discard phrases appearing in >10 chunks for candidate discovery only.
    for indexes in inverted.values():
        if len(indexes) <= 10:
            for offset, left in enumerate(indexes):
                for right in indexes[offset + 1:]:
                    shared[(left, right)] += 1
    candidates = []
    for (left, right), count in shared.items():
        smaller = min(len(sets[left]), len(sets[right]))
        if smaller < 40 or count < 25:
            continue
        intersection = len(sets[left] & sets[right])
        containment = intersection / smaller
        if containment >= 0.35:
            candidates.append({
                "ids": [rows[left]["id"], rows[right]["id"]],
                "shared_5_token_shingles": intersection,
                "shorter_text_shingle_fraction": round(containment, 4),
                "jaccard": round(intersection / len(sets[left] | sets[right]), 4),
                "screen": "high_text_overlap" if containment >= 0.65 else "partial_text_overlap",
                "whole_chunk_duplicate_status": "not_determined",
            })
    candidates.sort(key=lambda value: (-value["shorter_text_shingle_fraction"], value["ids"]))
    return [ids for ids in exact.values() if len(ids) > 1], candidates


REVIEWED_EXAMPLES = [
    ("part2_0001", "region_substring_collision", "Mexico is only mentioned as part of New Mexico. The Mexico region tag is unsupported as a separate country location. The chunk also extends from the encounter into author commentary and the next case introduction.", ["March 7, 2011, in Thoreau", "New Mexico", "Another incident in snow"]),
    ("part2_0002", "date_from_unrelated_commentary", "The opening railroad account places the event in winter 1950, with January recalled uncertainly. The selected August 1990 date belongs to later Desert Storm/B2 discussion, about 18,000 characters into this 12-page chunk. Do not correct the whole chunk to one incident date; split first.", ["winter in 1950, January", "Desert Storm in August 1990"]),
    ("part2_0068", "multiple_accounts_and_historical_quotation_date", "The opening Berry Creek account was reported in summer 2001. The selected August 20, 1805 date comes from a later Meriwether Lewis quotation. Multiple intervening accounts make one encounter date invalid.", ["In summer 2001", "August 20, 1805, Meriwether Lewis"]),
    ("part2_0243", "background_date_and_multiple_incidents", "1919 describes enlargement of Shaver Lake, not the dated encounter. The chunk also describes a 1901 railroad account and a separate Calawah story referring to summer 1946. County/state fields likewise span different stories.", ["enlarged the lake in 1919", "run in 1901", "summer of 1946"]),
    ("part1_0102", "correspondence_date_and_back_matter", "January 25, 2012 is Paul Hulsey's response date, not a stated encounter date. The nine-page chunk continues through commentary and the beginning of source references.", ["Paul Hulsey Wednesday, January 25, 2012", "Personal correspondence"]),
    ("part1_0103", "bibliography_and_biography_mislabeled_as_report", "This final Part 1 chunk begins at bibliography item 14 and continues through references and an illustrator biography. August 19, 2008 comes from citation 15; Arlington, Texas comes from a copyright attribution. It is not a standalone sighting record.", ["14. Oregon Bigfoot", "August 19, 2008", "Arlington, Texas", "RobRoy continues his quest"]),
    ("part2_0249", "multiple_incidents_and_road_name_region", "The opening account concerns fall 1998 in the Jedney (B.C.) area off the Alaska Highway. A later account is dated May 28, 2010 near Stuart Island; the chunk discusses British Columbia. Its sole Alaska region tag conflates a highway name with an encounter state, while the date is selected from a later account.", ["During the fall of 1998", "Alaska Highway", "May 28, 2010", "British Columbia today"]),
    ("part2_0250", "aggregate_claim_and_photo_captions", "This chunk combines a hearsay missing-person total, discussion of structures/hair and photo captions. Its 2013 label does not turn the material into one sighting or establish that missing people were Sasquatch encounters.", ["21 people", "gone missing in the Pitt Lake Region", "Evidence of bark stripping"]),
    ("part1_0033", "reporting_date_and_next_heading_contamination", "The narrative explicitly places the Fort Totten account in 1978, then signs it January 2001. The inherited date uses the signature date. Ontario appears in the next account's heading at the end of the chunk, not as this encounter's location.", ["just before dawn in 1978", "January 2001", "Bigfoot Tracks Weemusk First Nation, Ontario"]),
]

OVERLAP_REVIEWS = [
    (("part1_0033", "part1_0049"), "same_account_repeated_within_larger_chunk", "The Fort Totten/Silas Ironheart account appears again after the Portage Island account in part1_0049. These chunks must be segmented before incident deduplication.", ["I took this one lady back home"]),
    (("part2_0175", "part1_0006"), "repeated_historical_quotation_not_incident_duplicate", "Shared text is a historical quotation about clothing, shelter and winter subsistence. The match does not establish that either whole chunk is a duplicate encounter.", ["They wore no clothing of any description"]),
    (("part2_0195", "part1_0022"), "same_named_historical_account_retold", "Both versions identify George Brusseau's grandfather Elliott and the 1944 Nighthawk account of two Sasquatch fighting. Wording differs, so exact matching misses this repeated account.", ["George Brusseau", "grandfather Elliott"]),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        assert shadows("Thoreau, New Mexico", "New Mexico", "Mexico")
        assert not shadows("New Mexico and Mexico", "New Mexico", "Mexico")
        assert shadows("West Virginia", "West Virginia", "Virginia")
        assert date_errors({"year": 1900, "month": "February", "day": 29})
        assert not date_errors({"year": 2000, "month": "February", "day": 29})
        assert normalized("A\nquoted—case.") == "a quoted case"
        print("6 structural-audit helper assertions passed")
        return
    before = sha(CATALOG)
    rows = json.loads(CATALOG.read_text(encoding="utf-8"))
    books = {part: json.loads((PAGES / f"{part}-pages.json").read_text(encoding="utf-8")) for part in ("part1", "part2")}
    page_maps = {part: {page["physical_page"]: page["text"] for page in book["pages"]} for part, book in books.items()}
    by_id = {row["id"]: row for row in rows}
    types = defaultdict(Counter)
    schema_issues, invalid_dates, absent_years, first_year_differences, spans, source_errors = [], [], [], [], [], []
    region_collisions = []
    for row in rows:
        rid = row["id"]
        nested_types(row, result=types)
        if set(row) != EXPECTED_KEYS:
            schema_issues.append({"id": rid, "keys": sorted(row)})
        errors = date_errors(row["date"])
        if errors:
            invalid_dates.append({"id": rid, "date": row["date"], "errors": errors})
        selected_year = str(row["date"].get("year"))
        years = re.findall(r"\b(?:1[0-9]{3}|20[0-9]{2})\b", row["narrative"])
        if not re.search(r"\b" + re.escape(selected_year) + r"\b", row["narrative"]):
            absent_years.append(rid)
        if years and years[0] != selected_year:
            first_year_differences.append({"id": rid, "selected_year": row["date"].get("year"), "first_year_mentioned": int(years[0])})
        source = row["source"]
        start, end, part = source["page_start"], source["page_end"], source["pdf"]
        spans.append({"id": rid, "part": part, "page_start": start, "page_end": end,
                      "inclusive_pages": end - start + 1, "narrative_characters": len(row["narrative"])})
        if part not in books or type(start) is not int or type(end) is not int or not 1 <= start <= end <= books[part]["page_count"]:
            source_errors.append(rid)
        regions = row["location"].get("regions") or []
        for longer, shorter in (("New Mexico", "Mexico"), ("West Virginia", "Virginia")):
            if longer in regions and shorter in regions and shadows(row["narrative"], longer, shorter):
                region_collisions.append({"id": rid, "longer_region": longer, "unsupported_separate_region": shorter,
                                          "rule": "shorter name has no standalone occurrence after removing longer name"})
    exact, overlaps = textual_overlap(rows)
    for ids, disposition, assessment, phrases in OVERLAP_REVIEWS:
        pair = next(value for value in overlaps if set(value["ids"]) == set(ids))
        pair.update({"review_disposition": disposition, "assessment": assessment})
        pair["evidence"] = []
        for rid in ids:
            row = by_id[rid]
            src = row["source"]
            for phrase in phrases:
                needle = normalized(phrase)
                assert needle in normalized(row["narrative"]), (rid, phrase)
                matching = [number for number in range(src["page_start"], src["page_end"] + 1)
                            if needle in normalized(page_maps[src["pdf"]][number])]
                assert matching, (rid, phrase)
                pair["evidence"].append({"id": rid, "phrase": phrase, "verified_physical_pages": matching})
    examples = []
    for rid, issue, assessment, phrases in REVIEWED_EXAMPLES:
        row = by_id[rid]
        source = row["source"]
        source_pages = page_maps[source["pdf"]]
        evidence = []
        for phrase in phrases:
            needle = normalized(phrase)
            assert needle in normalized(row["narrative"]), (rid, "catalog phrase missing", phrase)
            matching_pages = [number for number in range(source["page_start"], source["page_end"] + 1)
                              if needle in normalized(source_pages[number])]
            assert matching_pages, (rid, "source phrase missing", phrase)
            evidence.append({"phrase": phrase, "verified_physical_pages": matching_pages})
        examples.append({"id": rid, "issue": issue, "assessment": assessment, "source": source,
                         "inherited_date": row["date"], "inherited_location": row["location"], "evidence": evidence})
    distribution = Counter(span["inclusive_pages"] for span in spans)
    report = {
        "audited_at": "2026-10-08", "catalog_path": str(CATALOG.relative_to(ROOT)), "catalog_sha256": before,
        "source_page_files": [{"part": part, "path": str((PAGES / f"{part}-pages.json").relative_to(ROOT)),
                               "file_sha256": sha(PAGES / f"{part}-pages.json"), "pdf_sha256": book["sha256"],
                               "physical_pages": book["page_count"]} for part, book in books.items()],
        "conclusion": "The 353 records are extraction chunks with inconsistent incident boundaries. They are not a validated count of sightings or independent incidents. The source text is valuable; inherited date/location/behavior attributes need incident-level re-extraction and review.",
        "counts": {"records": len(rows), "by_part": dict(Counter(row["source"]["pdf"] for row in rows)),
                   "unique_ids": len(by_id), "duplicate_id_count": len(rows) - len(by_id),
                   "exact_normalized_narrative_duplicate_groups": len(exact),
                   "text_overlap_candidate_pairs": len(overlaps),
                   "high_text_overlap_pairs": sum(pair["screen"] == "high_text_overlap" for pair in overlaps),
                   "manually_confirmed_repeated_account_pairs": 2,
                   "repeated_nonincident_quotation_pairs": 1,
                   "multi_page_chunks": sum(span["inclusive_pages"] > 1 for span in spans),
                   "chunks_at_least_6_pages": sum(span["inclusive_pages"] >= 6 for span in spans),
                   "source_span_errors": len(source_errors), "calendar_invalid_dates": len(invalid_dates),
                   "selected_year_absent_from_narrative": len(absent_years),
                   "selected_year_differs_from_first_mentioned_year_screen": len(first_year_differences),
                   "region_name_collision_flags": len(region_collisions),
                   "manually_confirmed_nonincident_only_chunks_minimum": 1,
                   "max_remaining_candidates_after_known_back_matter_exclusion": len(rows) - 1},
        "count_interpretation": "352 is only the number of remaining candidate chunks after excluding known back matter, not an upper/lower bound on incidents. Other chunks contain zero, one, or several incidents. Exact/near text matching cannot establish incident independence. First-year mismatches are a review screen, not proven errors.",
        "schema": {"top_level_key_issues": schema_issues, "nested_type_counts": {key: dict(value) for key, value in sorted(types.items())},
                   "notes": "Uniform top-level keys do not validate semantic attributes. Null behavior/physical-description fields are represented explicitly."},
        "span_distribution_inclusive_pages": {str(key): value for key, value in sorted(distribution.items())},
        "longest_chunks": sorted(spans, key=lambda value: -value["narrative_characters"])[:20],
        "invalid_source_span_ids": source_errors, "invalid_dates": invalid_dates,
        "selected_year_absent_ids": absent_years, "first_year_mismatch_screen": first_year_differences,
        "region_name_collision_flags": region_collisions,
        "exact_normalized_narrative_duplicate_groups": exact,
        "text_overlap_method": "Lowercase alphanumeric tokens, unique 5-token shingles; candidate discovery excludes shingles present in >10 chunks; compare candidates with >=25 shared discovery shingles and >=40 shingles in the smaller text. Report complete-set containment >=0.35; high overlap >=0.65. These are inspection candidates, not automatic merges.",
        "text_overlap_candidates": overlaps, "reviewed_examples": examples,
        "recommended_handling": "Retain the inherited catalog as a legacy extraction. Build source-anchored incident segments from the PDFs, separating narrative, commentary, correspondence, publications, references and captions. Keep event date distinct from publication/correspondence date. Assign geography only from each incident's evidence; do not import these chunks as 353 mapped sightings.",
        "catalog_modified": False,
    }
    assert sha(CATALOG) == before
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(report["counts"], indent=2))


if __name__ == "__main__":
    main()
