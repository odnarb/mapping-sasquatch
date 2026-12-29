"""Validate and summarize the saved Bobbie Short audit evidence (no network)."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INPUTS = {
    "coverage": "data/analysis/bobbie-short-audit/coverage.json",
    "structure": "research/bobbie-short-structure-audit.json",
    "part1": "research/bobbie-short-part1-audit.json",
    "part2": "research/bobbie-short-part2-audit.json",
    "images": "data/analysis/bobbie-short-audit/source-text/image-inventory.json",
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    inputs = {key: json.loads((ROOT / path).read_text(encoding="utf-8")) for key, path in INPUTS.items()}
    coverage, structure = inputs["coverage"], inputs["structure"]
    catalog_hash = sha(ROOT / "data/Bobbie-Short-sightings-catalog.json")
    for key in ("coverage", "structure", "part1", "part2"):
        if inputs[key]["catalog_sha256"] != catalog_hash:
            raise ValueError(f"Audit input {key} references a different catalog")
    pdfs, measurements = [], []
    total_gaps = 0
    for part in coverage["parts"]:
        review = inputs[part["pdf"]]
        expected_hash = review.get("source_sha256", review.get("source_pdf_sha256"))
        if part["sha256"] != expected_hash or sha(ROOT / part["source_path"]) != expected_hash:
            raise ValueError(f"Source hash mismatch: {part['pdf']}")
        expected_pages = set(range(1, part["page_count"] + 1))
        actual_pages = [page["physical_page"] for page in review["pages"]]
        if set(actual_pages) != expected_pages or len(actual_pages) != len(expected_pages):
            raise ValueError(f"Page classifications missing or duplicated: {part['pdf']}")
        expected_runs = {(page["physical_page"], run["token_start"], run["token_end_exclusive"])
                         for page in part["pages"] for run in page["candidate_missing_runs"]}
        decisions = review.get("missing_run_dispositions", review.get("candidate_missing_run_dispositions"))
        actual_runs = {(run["physical_page"], run["token_start"], run["token_end_exclusive"]) for run in decisions}
        if actual_runs != expected_runs or len(decisions) != len(expected_runs):
            raise ValueError(f"Missing-run decisions do not cover the screen: {part['pdf']}")
        total_gaps += len(decisions)
        pdfs.append({"part": part["pdf"], "path": part["source_path"], "sha256": expected_hash,
                     "physical_pages": part["page_count"]})
        measurements.append({key: value for key, value in part.items() if key != "pages"})
    images = inputs["images"]
    if images["page_count"] != sum(pdf["physical_pages"] for pdf in pdfs):
        raise ValueError("Image inventory page count differs")
    for document in images["documents"]:
        if sha(ROOT / document["source"]) != document["pdf_sha256"]:
            raise ValueError("Image inventory source changed")
    findings = {
        "part1": len(inputs["part1"]["findings"]),
        "part2": len(inputs["part2"]["findings"]),
        "whole_account_omission_findings_part1_minimum": inputs["part1"]["summary"]["confirmed_wholly_omitted_numbered_accounts_minimum"],
        "whole_account_omission_findings_part2": inputs["part2"]["summary"]["finding_categories"]["omitted_account"],
        "count_interpretation": "Finding/account-passage counts are not unique incident counts. Findings overlap structural examples; source accounts can contain several events or repeat events elsewhere.",
    }
    summary = {
        "schema_version": 1, "audited_at": "2026-10-08",
        "verdict": "incomplete_requires_rebuild",
        "conclusion": "Incomplete extraction with mixed account boundaries, repeated accounts, non-report rows and contaminated dates/locations;353rows are document chunks, not validated sightings. Rebuild account records before independent incident analysis.",
        "catalog_path": "data/Bobbie-Short-sightings-catalog.json", "catalog_sha256": catalog_hash,
        "catalog_modified": False, "pdfs": pdfs,
        "scope": {
            "pdf_pages_screened": sum(pdf["physical_pages"] for pdf in pdfs),
            "catalog_rows_screened": coverage["catalog_rows"],
            "all_pages_classified": True, "all_candidate_long_gaps_dispositioned": True,
            "missing_run_candidates_reviewed": total_gaps,
            "manual_review": "Targeted full extracted-page and catalog-boundary review plus selected rendered pages; not a hand-enumerated census of every incident.",
            "image_bearing_pages": images["image_bearing_pages_count"],
            "image_resource_references": images["image_resource_references_count"],
            "all_images_transcribed": False, "unique_incident_count_known": False,
            "external_archive_completeness_checked": False,
        },
        "text_preservation": measurements,
        "text_percentage_is_incident_recall": False,
        "declared_page_match_minimum_percent": min(row["declared_page_match_percent"] for row in coverage["records"]),
        "structural_counts": structure["counts"],
        "confirmed_nonincident_row_examples": inputs["part1"]["summary"]["confirmed_non_incident_row_examples"],
        "contextual_findings": findings,
        "limitations": coverage["limitations"] + [
            "Only the two local PDFs are in scope; a complete extraction of them would not establish coverage of the author's entire original archive.",
            "Gap screening can miss short omissions; paraphrased versions of apparently omitted accounts may appear elsewhere.",
            "No source claim or encounter authenticity was independently established. Existing dates/locations have not been corrected by this audit.",
        ],
        "report": "docs/bobbie-short-completeness-audit.md",
        "evidence_inputs": [{"path": path, "sha256": sha(ROOT / path)} for path in INPUTS.values()],
    }
    output = ROOT / "research/bobbie-short-completeness-audit.json"
    output.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"verdict": summary["verdict"], "pages": summary["scope"]["pdf_pages_screened"],
                      "rows": coverage["catalog_rows"], "gap_dispositions": total_gaps, "findings": findings}, indent=2))


if __name__ == "__main__":
    main()
