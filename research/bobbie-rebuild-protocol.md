# Bobbie Short rebuild review contract

Rebuild the two local PDF books as a catalog of **source accounts**, not verified events or a census of unique sightings. Read every paragraph in the assigned shard; do not use first-year/first-place extraction or reuse legacy segmentation. Preserve separately reported episodes and identify accounts that describe a series, traditions, tracks, hoaxes/disputes, or author experiences. A brief specific case embedded in commentary is eligible; generic behavior summaries and bibliography are context.

## Reviewer output

Write `research/bobbie-rebuild-{shard}.json` with:

```json
{
  "schema_version": 1,
  "shard": "part1",
  "reviewed_on": "2026-10-08",
  "source_units_sha256": "sha256 of assigned shard JSON file",
  "review_method": "Describe actual review, including image work and limits",
  "accounts": [
    {
      "key": "short-local-key",
      "title": "Specific witness/place account",
      "account_type": "first_person|secondhand|historical|traditional|evidence_only|author_experience|disputed_example|unspecified",
      "incident_scope": "single|multiple|uncertain",
      "spans": [{"start": "p1-0009-001", "end": "p1-0010-003"}],
      "event_date": {"text": null, "year": null, "month": null, "day": null, "year_end": null, "precision": "unknown", "qualifier": null, "evidence": []},
      "location": {"text": null, "country": null, "state_province": null, "county": null, "locality": null, "evidence": []},
      "other_dates": [],
      "notes": [],
      "related_keys": []
    }
  ],
  "context": [{"start": "p1-0001-001", "end": "p1-0008-005", "category": "editorial|general_discussion|reference|heading|illustration|other", "note": "What this material contains"}],
  "images": [{"unit": "p1-0003-img01", "review": "visual|metadata_only", "description": "Cover", "account_key": null, "transcription": null}],
  "coverage": {"read_all_text_units": true, "unresolved": []}
}
```

- IDs/order come from `data/analysis/bobbie-short-rebuild/{shard}-units.json`. Text includes physical PDF pages. A span is inclusive and can cross pages. Image units inside a span are attachments, not text.
- Prefer exact account boundaries. If only part of a unit belongs to an account, use single-unit span with optional `start_char` (inclusive) and `end_char` (exclusive), measured against the JSON unit `text`. This supports multiple distinct accounts within a paragraph. A multi-unit span may also give first-unit `start_char` and last-unit `end_char`. Avoid accidental overlap. Intentional shared source is allowed only with an explanatory `shared_source_note` on BOTH accounts. Source overlap alone does not establish a duplicate.
- Source narrative is assembled by the builder; do not rewrite or paste whole narratives into annotations. Multiple spans allow exclusion of intervening commentary. Small introduction/provenance context intrinsic to the account may remain in its narrative.
- Each evidence item is `{"unit":"...","quote":"exact text substring"}`. Date and location text/values must be supported by these quotes. Normalizing a stated state to its country is allowed; do not infer unstated event geography from witness residences, a citation, highways named for another state, or the next heading. Unknown values remain null. No coordinates, height, weight, or confidence scores inferred automatically.
- For image-only text, an evidence item may instead cite the image unit and include `"medium":"image_transcription"`. The quote must occur exactly in that image's manually reviewed `transcription` string, with `review: visual`. Keep publication/site-photo dates distinct from event dates here too.
- A distinct account found only in an image may have a span containing that image unit alone. The builder uses its reviewed manual transcription as the narrative; do not invent a surrounding text span. Link the image's `account_key` to the account.
- Event dates are distinct from reporting/publication dates. `other_dates` items are `{"role":"report|publication|background","text":"...","evidence":[...]}`. Retain seasons, circa dates, alternative years and ranges in date text/qualifier; avoid invented precision. Do not collapse multiple dated episodes into the first year.
- If a paragraph gives several short accounts, split with character offsets where possible. If the source intentionally describes an ongoing series with inseparable episodes, use `incident_scope: multiple`. Traditional stories remain distinctly typed and undated unless the source actually gives an occurrence date.
- `related_keys` use `{"key":"other-local-key","relationship":"same_account_retelling|possibly_related|continuation","note":"evidence"}`. Parent handles cross-shard links; list those in notes.
- Context ranges may cover units that also contain accounts: the builder keeps only unassigned text fragments as context. Cover every unit with either account spans or context, including every image. Use context categories to distinguish references, headings, and general discussion. Never label a missed account as context just to achieve coverage.
- Inspect all image-bearing pages visually (render modest-resolution contact sheets, then important pages at readable size). Embedded clipping text that adds report information requires a sourced manual transcription and linkage; captions should not become duplicate incidents. Clearly disclose any image not actually viewed.
- Read audit findings in `research/bobbie-short-part1-audit.json`, `research/bobbie-short-part2-audit.json`, and `research/bobbie-short-structure-audit.json` as regression checklists, not as the full account inventory.
- Only edit your assigned annotation file and optional shard-specific helper under `research/`. Rendering/temp files under `tmp/pdfs/bobbie-rebuild-{shard}` is allowed. Do not modify source units, the PDFs, legacy catalog, shared builder, registry or other reviewers' files.
- Summarize count, scope, difficult boundaries, possible duplicates, and any unresolved review honestly. Work through the entire shard before finishing.
