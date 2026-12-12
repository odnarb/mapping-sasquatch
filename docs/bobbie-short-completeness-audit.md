# Bobbie Short completeness audit

Audited October 8, 2026.

**Follow-up:** The [source-account rebuild](bobbie-short-rebuild.md) is complete. This audit documents the preserved legacy extraction; use the new catalog for research.

**Verdict: incomplete and unsuitable for sighting-level analysis in its current form.** The catalog's 353 rows are extracted text chunks with inconsistent account boundaries. They omit report passages, combine unrelated accounts, repeat some accounts and sometimes assign dates or locations from commentary, references or neighboring reports.

The existing narratives remain useful as a searchable reference. Rebuild individual account records from the PDFs before combining this source with the reviewed BFRO data. The original catalog and PDFs are preserved, with hashes recorded in the audit.

## Scope and method

The audit covers the locally acquired [Part 1 PDF](../data/references/The-de-facto-Sasquatch-Behaviors-PART-1.pdf), [Part 2 PDF](../data/references/The-de-facto-Sasquatch-Behaviors-PART-2.pdf) and [existing JSON catalog](../data/Bobbie-Short-sightings-catalog.json). It does not establish coverage of all material ever published by Bobbie Short or validate the reported encounters themselves.

- Screened **all 563 physical PDF pages** and **all 353 catalog rows**.
- Compared normalized five-word and ten-word sequences to measure preservation of extractable source text, then checked each row against its declared source page range.
- Reviewed candidate missing passages in their source context and checked specific date, location, repeated-account and non-report examples.
- Used separate reviews for each volume and an independent structural review. Page classifications are screening labels; they are not a manual census of every incident.
- Visually checked selected pages to confirm pagination, covers, illustrations and image-only material. Text extraction excludes details visible only in images; not every image was transcribed.

The image-resource inventory identifies 47 image-bearing pages: 20 in Part 1 and 27 in Part 2. It records 51 image resource references; those are not counts of reports or newspaper clippings.

Physical page numbers are one-based. Printed body-page numbers matched the inspected physical pages.

## Coverage results

| Measure | Part 1 | Part 2 |
| --- | ---: | ---: |
| PDF pages screened | 157 | 406 |
| Existing catalog chunks | 103 | 250 |
| Extractable source tokens | 75,522 | 182,854 |
| Source tokens participating in matching five-word sequences | 97.340% | 96.887% |
| Source tokens participating in matching ten-word sequences | 97.282% | 96.754% |
| Pages with an unmatched run of at least 25 words | 9 | 27 |
| Pages outside every declared catalog range | 1–6 | 1–6 and 170 |

These percentages measure **extractable text preservation, not sighting completeness**. They include commentary and bibliography, exclude image-only text, and can match repeated wording elsewhere in the same volume. A page appearing in a row's source range does not mean its entire text was retained.

Every catalog narrative has at least 95.8% of its normalized tokens supported by five-word matches within its declared PDF page range. The main problem is therefore loss and grouping of source material plus unreliable attributes, rather than wholesale invention of the narrative text.

There are 353 unique IDs and no exact normalized full-narrative duplicates. However, **272 rows span multiple pages**, including **21 spanning at least six pages**. Exact text uniqueness does not establish independent accounts.

## Confirmed missing material

| Source pages | Finding | Required treatment |
| --- | --- | --- |
| Part 1, 65–66 | Numbered account **(2)** describes an Owens Valley / San Carlos / Chrysopolis footprint account attributed to Guy Chaffee Earl's *Indian Legends and Songs* through Peter Guttilla. The surrounding catalog chunks retain account (1) and resume at (3), omitting (2). | Recover the complete account and its historical/secondhand provenance. Preserve approximate date wording. |
| Part 2, 4–7 | Six opening road-account narratives precede the first retained Octavio Ramos report: an I-5 fuel hauler, Amos Washington, Steven M., women near Lincoln in Montana, a separate I-80 driver and Wayne A.M. | Recover separate accounts. The fuel hauler describes two sightings, so six narrative accounts is not necessarily six incidents. |
| Part 2, 169–171 | The Sleepy Cat Mountain account loses substantial narrative, including all of physical page 170. The page is ordinary readable report text, not a blank or illustration. | Recover the full account from source context, including uncertain dating and witness attribution. |
| Other flagged body pages | Additional omissions include report bodies, narrative beginnings, follow-up, source credits and commentary. Their individual dispositions are recorded in the two volume reviews. | Use the page-by-page evidence ledgers; do not turn every unmatched text run into a new incident. |

The opening omissions and the internally omitted numbered account demonstrate that the catalog is incomplete even where overall text preservation is high. The exact number of distinct missing incidents remains unknown until accounts are consistently segmented and repeated versions reconciled.

## Confirmed date and location problems

| Catalog row | Inherited value | What the source establishes |
| --- | --- | --- |
| `part2_0002` | August 1990; one location for a 12-page chunk | The opening railroad account on page 9 recalls winter 1950, with January uncertain. August 1990 belongs to later Desert Storm commentary on page 15. Split the chunk before assigning an encounter date. |
| `part2_0068` | August 20, 1805 | Page 124 opens with a summer 2001 Berry Creek account. The 1805 date comes from a Meriwether Lewis quotation on page 126, after other accounts. |
| `part2_0243` | 1919 | Page 387 uses 1919 for enlargement of Shaver Lake, then includes a 1901 railroad story and a separate Calawah account referring to summer 1946. |
| `part1_0033` | January 2001; North Dakota and Ontario | Page 68 places the Fort Totten account in 1978. January 2001 is the signature/reporting date; Ontario belongs to the next account's heading. |
| `part1_0102` | January 25, 2012 | Page 144 identifies Paul Hulsey's correspondence date. The nine-page chunk includes multiple accounts and the beginning of references. |
| `part2_0222` | 1880; South Kortright, Delaware | Page 363 uses 1880 for construction of a farmhouse. It places South Kortright in Delaware County, New York, not the state of Delaware. |
| `part2_0249` | May 28, 2010; Alaska | Pages 399–401 combine a fall 1998 Jedney, B.C. account with a 2010 account and other material. “Alaska Highway” does not place the Jedney encounter in Alaska. |
| `part1_0103` | August 19, 2008; Arlington, Texas | Pages 153–157 are bibliography, an epigraph and illustrator biography. The date comes from citation 15; Arlington is an author's copyright attribution. This row is not a standalone sighting. |

The structural screen also flags **21 unsupported shorter region labels**: 15 “Mexico” labels appearing only inside “New Mexico,” and six “Virginia” labels appearing only inside “West Virginia.” These are separate from the more complex cross-account location errors above.

All 353 inherited years appear somewhere in their narrative chunks, and the calendar values are syntactically valid. Those checks therefore do not validate encounter dates. **76 rows select a year different from the first year mentioned**; this is a review queue, not a count of 76 proven errors. The first mentioned year must not become an automatic replacement rule.

## Repeated accounts and non-report material

- **Fort Totten / Silas Ironheart:** repeated in `part1_0033` and within `part1_0049`, on pages 68 and 83.
- **George Brusseau's grandfather Elliott / Nighthawk account:** retold in `part1_0022` and `part2_0195`, on Part 1 page 56 and Part 2 page 321.
- **Bobbie Short's 1985 California encounter:** presented in prose in `part1_0003` and retold in the interview in `part1_0004`, which also includes a separate Arizona account.
- A shared historical quotation in `part1_0006` and `part2_0175` is repeated background text, not proof of a duplicated encounter.
- At least four Part 1 rows are confirmed non-incident material: `part1_0001` is aggregate exposition, and `part1_0057`, `part1_0058` and `part1_0103` are references/back matter. Excluding these does not make the remaining chunks a valid sighting count.
- `part2_0250` includes an aggregate missing-person claim and photo captions. Neither should automatically become a Sasquatch encounter.

Some relevant detail is in embedded images. Part 1 page 152 includes a newspaper clipping about the Nevada test-site account summarized on page 151. The clipping adds details absent from extracted text, including an estimated height, distance from Las Vegas and a statement that investigators found no tracks. This is lost detail for an already represented account, not evidence of an additional incident.

## Audit artifacts

- [Audit summary](../research/bobbie-short-completeness-audit.json): verdict, scope, input hashes and measurements.
- [Part 1 page review](../research/bobbie-short-part1-audit.json) and [Part 2 page review](../research/bobbie-short-part2-audit.json): classifications, confirmed findings and missing-passage dispositions.
- [Structural review](../research/bobbie-short-structure-audit.json): all flagged IDs, field types, overlap candidates and evidence-checked examples.
- [Text coverage ledger](../data/analysis/bobbie-short-audit/coverage.json): per-page and per-row measurements, with candidate missing passages.
- [Image inventory](../data/analysis/bobbie-short-audit/source-text/image-inventory.json): pages containing embedded images; inclusion does not mean those images were transcribed.

The source register records this audit separately from scrape and publication dates. Performing this audit did not refresh the source publications.

## Required rebuild before analysis

1. Preserve the current JSON as a legacy extraction and retain both PDF hashes.
2. Inventory every account boundary, separating reports from commentary, bibliography, illustrations and historical quotations. Recover the confirmed missing passages and examine image-only evidence.
3. Give accounts stable IDs tied to physical pages and passage boundaries. Allow an account to describe multiple incidents; link repeated versions without discarding their provenance.
4. Re-extract encounter dates separately from publication, correspondence, citation and background dates. Preserve unknown values, ranges and seasonal precision.
5. Assign geography, behaviors and evidence only from the relevant account. A mention of tracks is not equivalent to tracks supporting that specific report.
6. Validate the resulting account inventory against every source page. Then review cross-source matches with BFRO before counting independent incidents.

This audit establishes failure of completeness and record integrity. It does not supply a corrected incident catalog or an exact incident-recall percentage.

## Reproducing the checks

Extract the PDFs with a Python environment containing `pypdf`:

```powershell
python -B scripts/extract_bobbie_short.py
python -B scripts/inventory_bobbie_images.py
```

Run the local audits and coverage fixtures:

```powershell
python -B scripts/audit_bobbie_coverage.py
python -B scripts/audit_bobbie_structure.py
python -B -m unittest discover -s scripts -p test_bobbie_coverage.py -v
python -B scripts/summarize_bobbie_audit.py
python -B scripts/update_source_registry.py
```

Automated outputs are reproducible from the saved inputs. The volume reviews contain contextual decisions and require re-review if the PDFs or catalog change.
