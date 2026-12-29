# Bobbie Short source-account rebuild

Local build: **2026-10-08T17:15:10.097648Z**. This replaces the legacy extraction for research use. The original 353-row catalog and both PDFs remain unchanged.

The rebuilt catalog contains **1,006 source accounts** across **563 physical PDF pages**. A source account is a telling or evidence report, not a verified sighting or necessarily one incident. Several describe ongoing activity, and some retell the same account.

## Files to use

| File | Purpose |
| --- | --- |
| [Reviewed account catalog](../data/Bobbie-Short-accounts-reviewed.json) | Titles, account types, event dates, places, narratives, evidence quotes and exact PDF spans. |
| [Account groups](../data/analysis/bobbie-short-rebuild/account-groups.json) | Known same-account retellings linked without deleting versions. |
| [Context](../data/analysis/bobbie-short-rebuild/context.json) | Commentary, headings, references and other non-account text. |
| [Image review](../data/analysis/bobbie-short-rebuild/images.json) | All image resources; manual transcriptions and account attachments where applicable. |
| [Coverage ledger](../data/analysis/bobbie-short-rebuild/coverage-ledger.json) | Every source unit and every physical page, including blank closing pages. |
| [Legacy crosswalk](../data/analysis/bobbie-short-rebuild/legacy-crosswalk.json) | Text-overlap links from all 353 old chunks; these are not inherited event identities. |
| [Manifest](../data/analysis/bobbie-short-rebuild/manifest.json) | Source/input/output hashes, build time, counts and limitations. |
| [Regression results](../research/bobbie-rebuild-validation.json) | Checks against the concrete omissions and errors found in the audit. |

## Coverage

| Measure | Count |
| --- | ---: |
| Part1 accounts | 272 |
| Part2 accounts | 734 |
| Source units accounted for | 3,419 |
| Unclassified source units | 0 |
| Image resources visually reviewed | 51 |
| Accounts with a stated/qualified event year | 366 |
| Accounts with a named reported location | 808 |
| Groups containing known retellings | 33 |
| Targeted regression checks passed | 53 |

### Account types

| Type | Accounts |
| --- | ---: |
| author experience | 8 |
| disputed example | 32 |
| evidence only | 142 |
| fictional example | 1 |
| first person | 126 |
| historical | 88 |
| secondhand | 525 |
| traditional | 60 |
| unspecified | 24 |

### Incident scope

| Scope within account | Accounts |
| --- | ---: |
| multiple | 187 |
| single | 806 |
| uncertain | 13 |

## What changed

- Re-read the books paragraph by paragraph and segmented individual source accounts, including short cases inside larger passages. Separately described episodes were split where the source supports a boundary; ongoing or inseparable series are labeled `multiple` or `uncertain`.
- Recovered the missing Owens Valley footprint account, the opening Part 2 road accounts, Sleepy Cat Mountain, and the other audited omissions. Restored lost beginnings, continuations and source attributions.
- Removed bibliography, credits and broad author commentary from account counting. Traditional narratives, disputed examples and physical-evidence claims remain explicitly typed.
- Re-extracted dates and places from each account with supporting quotes. Event dates are separate from report/publication/background dates. The Kamchatka story no longer inherits Idaho, and the South Kortright farmhouse no longer inherits its 1880 construction year as the encounter date.
- Linked known repeated tellings. Shared series and possibly related accounts remain distinct relationships, without automatic merging based on similar words.
- Reviewed all image-bearing pages and preserved report-relevant image text as identified manual transcriptions. The Nevada newspaper clipping is attached to its existing report rather than counted as another event.

One military anecdote is explicitly attributed by the book to an excerpt from *The Journal of Patrick Seamus Flaherty*. It is labeled `fictional_example`, with its diary date retained only as background. Scholastic classifies the cited book as historical fiction: [publisher catalog, page 15](https://www.scholastic.com/internationalsales/sts/61311sts/June_2012_New_Release_Update.pdf). The [verification record](../research/bobbie-rebuild-external-verification.json) preserves the source chain.

## How to analyze it

Read `accounts` from the catalog. Use `account_type`, `incident_scope`, `event_date.precision` and `event_date.qualifier` when filtering. A non-null year can be approximate or the beginning of a range; inspect `year_end` and the original date text. Null means the source did not establish a usable value in this review.

Use `account_group_id` to identify reviewed retellings. Do not sum these groups as unique sightings: one group can describe several episodes, repeated reports can remain undiscovered, and these books overlap BFRO and other sources. `overlapping_account_series` identifies a shared episode/series where the records have different scopes; those links do not collapse groups.

The `source.fragments` offsets refer to stable layout-extraction units. Narrative spacing is recovered from ordinary PDF text only when the non-whitespace characters align (allowing PDF line-wrap hyphens); otherwise the original layout text remains. Metadata evidence quotes refer to the layout units or to an explicitly labeled manual image transcription. PDF physical page numbers are used throughout.

No coordinates, physical measurements or behavioral labels were inherited from the old catalog. Those require their own supported extraction before quantitative use. The application map still uses its reviewed BFRO data; this catalog is a separate research input.

## Review limits

All retained text units were read and assigned, and the ledger checks that no substantive fragment was silently dropped. That conservation check does not prove perfect semantic segmentation of every passing reference. Source spelling, historical claims, witness credibility, approximate chronology and ambiguous locations remain source limitations.

This is a rebuild of two local books, not a new website crawl or the complete Bigfoot Encounters archive. The last source acquisition dates remain unchanged in the [source activity document](source-activity.md). The [earlier completeness audit](bobbie-short-completeness-audit.md) remains the record of the legacy extraction's failures.

## Reproduce the build

The source PDFs, saved text extraction, stable units and manual annotations must be present. The builder checks their hashes and rejects stale or incomplete review annotations. The data folder is ignored by Git; preserve it with project backups.

```powershell
python -B scripts/build_bobbie_accounts.py
python -B scripts/validate_bobbie_rebuild.py
python -B scripts/summarize_bobbie_rebuild.py
python -B scripts/update_source_registry.py
python -B -m unittest discover -s scripts -p test_bobbie_accounts.py -v
```

If the source PDFs change, prepare new units with `scripts/prepare_bobbie_rebuild.py` using pypdf, then review the changed source before building. Do not simply reuse the annotations with new hashes.
