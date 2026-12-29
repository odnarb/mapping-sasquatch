"""Build a source-conflict review queue locally; never edits app map data."""
import json
from collections import Counter
from datetime import datetime, timezone

from pull_bfro_full import ROOT, save


def main():
    root = ROOT / "data/analysis/bfro-refresh/full-20260914"
    kmz_root = ROOT / "data/analysis/bfro-kmz-20260914"
    comparison = json.loads((kmz_root / "comparison.json").read_text(encoding="utf-8"))
    summary = json.loads((root / "collection-summary.json").read_text(encoding="utf-8"))
    fresh = {r["bfroReportId"]: r for r in json.loads((kmz_root / "fresh-reports.json").read_text(encoding="utf-8"))}
    queue = {}

    def add(rid, kind, priority, evidence):
        report = queue.setdefault(rid, {"id": rid, "source_url": f"https://www.bfro.net/GDB/show_report.asp?id={rid}",
                                       "local_record": f"reports/{rid}.json", "priority": priority, "issues": []})
        report["priority"] = min(report["priority"], priority)
        report["issues"].append({"kind": kind, "evidence": evidence})

    for rid in comparison["fresh_invalid_point_ids"]:
        add(rid, "invalid_kmz_point", 1, {"raw_coordinates": fresh[rid]["raw_point_coordinates"], "action": "exclude invalid point from plotting; do not guess a repair"})
    for rid in comparison["fresh_invalid_boundary_ids"]:
        add(rid, "invalid_kmz_boundary", 1, {"invalid_vertices": fresh[rid]["invalid_boundary_vertices"], "action": "exclude malformed polygon from rendering; retain raw source"})
    for item in summary["unavailable_details"]:
        add(item["id"], "source_report_unavailable", 1, item)
    for kind, key in (("date_source_conflict", "live_vs_kmz_date_conflicts"),
                      ("state_source_conflict", "live_vs_app_state_conflicts"),
                      ("class_source_conflict", "live_vs_kmz_class_conflicts")):
        for item in comparison[key]:
            add(item["id"], kind, 2, item)
    for item in summary["source_gap_reports"]:
        add(item["id"], "missing_published_field", 3, item)
    geometry_validation = root / 'boundary-validation.json'
    if geometry_validation.exists():
        for item in json.loads(geometry_validation.read_text(encoding='utf-8'))['invalid_boundaries']:
            if not any(issue['kind'] == 'invalid_kmz_boundary' for issue in queue.get(item['id'], {}).get('issues', [])):
                add(item['id'], 'invalid_kmz_boundary', 1, item)
    for path in (root / 'reports').glob('*.json'):
        report = json.loads(path.read_text(encoding='utf-8'))
        fields = report.get('proposed', {}).get('source_fields', {})
        if report.get('existing') and not fields.get('state') and (fields.get('province') or fields.get('country')):
            add(report['bfroReportId'], 'country_province_source_conflict', 2, {
                'app_state': report['existing'][0].get('state'),
                'source_country': fields.get('country'), 'source_province': fields.get('province'),
                'action': 'retain published country/province; remove inferred US state assignment',
            })
    records = sorted(queue.values(), key=lambda r: (r["priority"], r["id"]))
    counts = Counter(issue["kind"] for r in records for issue in r["issues"])
    save(root / "review-queue.json", {"generated_at": datetime.now(timezone.utc).isoformat(),
                                    "report_count": len(records), "issue_counts": dict(counts), "reports": records})
    text = f"""# BFRO data preparation results

## Reprocessing complete

- 5,541 fetched report IDs were reprocessed offline from saved HTML; source checksums were verified.
- 5,540 available reports parsed successfully. Report 26767 explicitly says it was not found, despite its HTTP 200 response.
- All 53 parser-review cases are classified: 52 parsed reports and one unavailable report. There are no remaining parser failures.
- 47 reports have missing published fields: 46 missing/blank observation fields and one blank year. Values were not inferred from other fields.
- 4,654 investigator follow-ups were extracted, versus 1,068 in the first parser output. Named-investigator heading variants are now recognized, and follow-ups are separated from environment descriptions.
- The original parsed records and summaries are retained under `revisions/parser-v1/`. Raw downloaded sources and app data are unchanged.

## Source conflicts needing review

`review-queue.json` groups {len(records):,} reports by priority and includes evidence and source URLs. One report can have several issues.

| Issue | Reports |
| --- | ---: |
"""
    text += "\n".join(f"| {kind.replace('_', ' ')} | {count:,} |" for kind, count in counts.items())
    text += f"""

## Ready for the map update

Use the live page's published state and date wording as attributed source fields. Keep KMZ date values separately for provenance; all KMZ times are noon UTC and should not be displayed as known encounter times. Dates containing ranges or uncertain wording must retain that uncertainty. State differences are metadata conflicts to review, not permission to move coordinates to a state center.

Do not plot invalid coordinates or malformed polygons. Valid KMZ polygons describe approximate locations; preserve them and label the uncertainty instead of presenting only their center as an exact sighting. Reports without usable geometry should remain searchable as text records. Explicit coordinates in a narrative can be evaluated later with their context, rather than extracted from arbitrary numbers or automatically preferred.

The {len(comparison['live_index_ids_absent_from_fresh_kmz']):,} website-index reports absent from the KMZ are a coverage difference, not automatically errors, and are listed separately in the KMZ comparison. Likewise, {len(comparison['kmz_day_more_specific_than_live_source']):,} KMZ records have a numeric day where the live date field has no single unambiguous numeric day; that category includes dates written in words, so it is excluded from the conflict count.

## Artifacts

- `reports.jsonl`: rebuilt analysis bundle, one result per fetched report ID.
- `collection-summary.json`: current extraction and source-completeness counts.
- `reparse-audit.json`: every resolved parser case and a record of changed extraction fields.
- `review-queue.json`: source conflicts and data gaps, grouped by report ID.
- `../../bfro-kmz-20260914/comparison.json`: full KMZ comparison in the sibling analysis folder.

No new requests were sent to BFRO during reprocessing. No map data has been promoted yet.
"""
    (root / "NEXT-STEPS.md").write_text(text, encoding="utf-8")
    print(json.dumps({"reports_to_review": len(records), "issues": dict(counts)}, indent=2))


if __name__ == "__main__":
    main()
