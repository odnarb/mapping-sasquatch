"""Write the reader-facing rebuild notes from the validated local outputs."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "data/analysis/bobbie-short-rebuild"


def main():
    manifest = json.loads((ROOT/f"{BASE}/manifest.json").read_text(encoding="utf-8"))
    validation = json.loads((ROOT/"research/bobbie-rebuild-validation.json").read_text(encoding="utf-8"))
    if validation["failed"] or validation["catalog_sha256"] != manifest["catalog_sha256"]:
        raise ValueError("Rebuild validation is failed or stale")
    path = ROOT/manifest["catalog_path"]
    if hashlib.sha256(path.read_bytes()).hexdigest() != manifest["catalog_sha256"]:
        raise ValueError("Catalog changed after validation")
    counts = manifest["counts"]
    lines = ["# Bobbie Short source-account rebuild", "",
        f"Local build: **{manifest['built_at']}**. This replaces the legacy extraction for research use. The original 353-row catalog and both PDFs remain unchanged.", "",
        f"The rebuilt catalog contains **{counts['source_accounts']:,} source accounts** across **563 physical PDF pages**. A source account is a telling or evidence report, not a verified sighting or necessarily one incident. Several describe ongoing activity, and some retell the same account.", "",
        "## Files to use", "",
        "| File | Purpose |", "| --- | --- |",
        f"| [Reviewed account catalog](../{manifest['catalog_path']}) | Titles, account types, event dates, places, narratives, evidence quotes and exact PDF spans. |",
        f"| [Account groups](../{BASE}/account-groups.json) | Known same-account retellings linked without deleting versions. |",
        f"| [Context](../{BASE}/context.json) | Commentary, headings, references and other non-account text. |",
        f"| [Image review](../{BASE}/images.json) | All image resources; manual transcriptions and account attachments where applicable. |",
        f"| [Coverage ledger](../{BASE}/coverage-ledger.json) | Every source unit and every physical page, including blank closing pages. |",
        f"| [Legacy crosswalk](../{BASE}/legacy-crosswalk.json) | Text-overlap links from all 353 old chunks; these are not inherited event identities. |",
        f"| [Manifest](../{BASE}/manifest.json) | Source/input/output hashes, build time, counts and limitations. |",
        "| [Regression results](../research/bobbie-rebuild-validation.json) | Checks against the concrete omissions and errors found in the audit. |", "",
        "## Coverage", "",
        "| Measure | Count |", "| --- | ---: |",
        f"| Part1 accounts | {counts['by_part'].get('part1',0):,} |",
        f"| Part2 accounts | {counts['by_part'].get('part2',0):,} |",
        f"| Source units accounted for | {counts['source_units']:,} |",
        f"| Unclassified source units | {counts['unclassified_units']} |",
        f"| Image resources visually reviewed | {counts['image_reviews'].get('visual',0)} |",
        f"| Accounts with a stated/qualified event year | {counts['accounts_with_event_year']:,} |",
        f"| Accounts with a named reported location | {counts['accounts_with_named_location']:,} |",
        f"| Groups containing known retellings | {counts['groups_with_known_retellings']} |",
        f"| Targeted regression checks passed | {validation['passed']} |", "",
        "### Account types", "", "| Type | Accounts |", "| --- | ---: |"]
    lines += [f"| {kind.replace('_',' ')} | {count:,} |" for kind, count in sorted(counts["by_account_type"].items())]
    lines += ["", "### Incident scope", "", "| Scope within account | Accounts |", "| --- | ---: |"]
    lines += [f"| {kind} | {count:,} |" for kind, count in sorted(counts["by_incident_scope"].items())]
    lines += ["", "## What changed", "",
        "- Re-read the books paragraph by paragraph and segmented individual source accounts, including short cases inside larger passages. Separately described episodes were split where the source supports a boundary; ongoing or inseparable series are labeled `multiple` or `uncertain`.",
        "- Recovered the missing Owens Valley footprint account, the opening Part 2 road accounts, Sleepy Cat Mountain, and the other audited omissions. Restored lost beginnings, continuations and source attributions.",
        "- Removed bibliography, credits and broad author commentary from account counting. Traditional narratives, disputed examples and physical-evidence claims remain explicitly typed.",
        "- Re-extracted dates and places from each account with supporting quotes. Event dates are separate from report/publication/background dates. The Kamchatka story no longer inherits Idaho, and the South Kortright farmhouse no longer inherits its 1880 construction year as the encounter date.",
        "- Linked known repeated tellings. Shared series and possibly related accounts remain distinct relationships, without automatic merging based on similar words.",
        "- Reviewed all image-bearing pages and preserved report-relevant image text as identified manual transcriptions. The Nevada newspaper clipping is attached to its existing report rather than counted as another event.", "",
        "One military anecdote is explicitly attributed by the book to an excerpt from *The Journal of Patrick Seamus Flaherty*. It is labeled `fictional_example`, with its diary date retained only as background. Scholastic classifies the cited book as historical fiction: [publisher catalog, page 15](https://www.scholastic.com/internationalsales/sts/61311sts/June_2012_New_Release_Update.pdf). The [verification record](../research/bobbie-rebuild-external-verification.json) preserves the source chain.", "",
        "## How to analyze it", "",
        "Read `accounts` from the catalog. Use `account_type`, `incident_scope`, `event_date.precision` and `event_date.qualifier` when filtering. A non-null year can be approximate or the beginning of a range; inspect `year_end` and the original date text. Null means the source did not establish a usable value in this review.", "",
        "Use `account_group_id` to identify reviewed retellings. Do not sum these groups as unique sightings: one group can describe several episodes, repeated reports can remain undiscovered, and these books overlap BFRO and other sources. `overlapping_account_series` identifies a shared episode/series where the records have different scopes; those links do not collapse groups.", "",
        "The `source.fragments` offsets refer to stable layout-extraction units. Narrative spacing is recovered from ordinary PDF text only when the non-whitespace characters align (allowing PDF line-wrap hyphens); otherwise the original layout text remains. Metadata evidence quotes refer to the layout units or to an explicitly labeled manual image transcription. PDF physical page numbers are used throughout.", "",
        "No coordinates, physical measurements or behavioral labels were inherited from the old catalog. Those require their own supported extraction before quantitative use. The application map still uses its reviewed BFRO data; this catalog is a separate research input.", "",
        "## Review limits", "",
        "All retained text units were read and assigned, and the ledger checks that no substantive fragment was silently dropped. That conservation check does not prove perfect semantic segmentation of every passing reference. Source spelling, historical claims, witness credibility, approximate chronology and ambiguous locations remain source limitations.", "",
        "This is a rebuild of two local books, not a new website crawl or the complete Bigfoot Encounters archive. The last source acquisition dates remain unchanged in the [source activity document](source-activity.md). The [earlier completeness audit](bobbie-short-completeness-audit.md) remains the record of the legacy extraction's failures.", "",
        "## Reproduce the build", "",
        "The source PDFs, saved text extraction, stable units and manual annotations must be present. The builder checks their hashes and rejects stale or incomplete review annotations. The data folder is ignored by Git; preserve it with project backups.", "",
        "```powershell", "python -B scripts/build_bobbie_accounts.py", "python -B scripts/validate_bobbie_rebuild.py", "python -B scripts/summarize_bobbie_rebuild.py", "python -B scripts/update_source_registry.py", "python -B -m unittest discover -s scripts -p test_bobbie_accounts.py -v", "```", "",
        "If the source PDFs change, prepare new units with `scripts/prepare_bobbie_rebuild.py` using pypdf, then review the changed source before building. Do not simply reuse the annotations with new hashes.", ""]
    (ROOT/"docs/bobbie-short-rebuild.md").write_text("\n".join(lines), encoding="utf-8")
    print("Wrote docs/bobbie-short-rebuild.md")


if __name__ == "__main__":
    main()
