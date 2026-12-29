"""Build an offline analysis bundle from a finished full pull; no network access."""
import argparse
import hashlib
import json
import re
from collections import Counter

from pull_bfro_full import ROOT, save


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_name")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]+", args.run_name):
        parser.error("Invalid run name")
    root = ROOT / "data/analysis/bfro-refresh" / args.run_name
    status = json.loads((root / "status.json").read_text(encoding="utf-8"))
    if status["status"] not in {"completed", "completed_with_review_items"}:
        parser.error("Pull has not finished; no final bundle produced")
    checkpoint = json.loads((root / "checkpoint.json").read_text(encoding="utf-8"))
    original = json.loads((root / "input.json").read_text(encoding="utf-8-sig"))
    expected = set(checkpoint["discovered_ids"]) | {r["bfroReportId"] for rows in original.values() for r in rows}
    paths = sorted((root / "reports").glob("*.json"), key=lambda p: int(p.stem))
    actual = {int(p.stem) for p in paths}
    if expected != actual:
        raise RuntimeError(f"Coverage mismatch: {len(expected - actual)} missing, {len(actual - expected)} unexpected")
    counts, flags, states, parse_errors = Counter(), Counter(), Counter(), Counter()
    missing, needs_review, source_gaps, unavailable_details = [], [], [], []
    temporary = root / "reports.jsonl.tmp"
    with temporary.open("w", encoding="utf-8") as stream:
        for path in paths:
            report = json.loads(path.read_text(encoding="utf-8"))
            if report["bfroReportId"] != int(path.stem):
                raise RuntimeError("Report ID mismatch: " + str(path))
            provenance = report.get("provenance")
            if provenance:
                raw = (root / "cache" / provenance["snapshot"]).read_bytes()
                if hashlib.sha256(raw).hexdigest() != provenance["sha256"]:
                    raise RuntimeError("Source checksum mismatch: " + str(path))
            counts[report["status"]] += 1
            flags.update(report.get("flags", []))
            if report["status"] == "parsed":
                fields = report["proposed"]["source_fields"]
                states[fields.get("state") or fields.get("province") or fields.get("country") or "unspecified"] += 1
                if report["proposed"].get("source_missing_fields"):
                    source_gaps.append({"id": report["bfroReportId"], "fields": report["proposed"]["source_missing_fields"]})
            elif report["status"] == "unavailable":
                missing.append(report["bfroReportId"])
                unavailable_details.append({"id": report["bfroReportId"], "http_status": report["http_status"], "reason": report.get("source_unavailable_reason", "HTTP response indicates unavailable")})
            else:
                needs_review.append(report["bfroReportId"])
                parse_errors[report.get("parse_error", "unspecified")] += 1
            stream.write(json.dumps(report, ensure_ascii=False) + "\n")
    temporary.replace(root / "reports.jsonl")
    result = {"run_status": status, "report_count": len(paths), "status_counts": dict(counts),
              "flag_counts": dict(flags), "source_region_counts": dict(states),
              "missing_report_ids": missing, "parser_review_ids": needs_review,
              "source_gap_reports": source_gaps, "unavailable_details": unavailable_details,
              "parser_error_counts": dict(parse_errors), "report_source_hashes_verified": True,
              "coverage": "All linked report IDs discovered by this crawl plus all input report IDs have result records; unavailable reports and parsing failures remain explicitly marked."}
    save(root / "collection-summary.json", result)
    print(json.dumps({"report_count": len(paths), "status_counts": dict(counts), "flag_counts": dict(flags)}, indent=2))


if __name__ == "__main__":
    main()
