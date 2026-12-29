"""Reprocess a finished pull offline, preserving v1 output and raw snapshots."""
import argparse
import hashlib
import json
import re
import shutil
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from pull_bfro_full import ROOT, save
from scrape_bfro import PARSER_VERSION, ReportUnavailable, parse_report


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_name")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]+", args.run_name):
        parser.error("Invalid run name")
    root = ROOT / "data/analysis/bfro-refresh" / args.run_name
    status = read(root / "status.json")
    if not status["status"].startswith("completed"):
        parser.error("The download must be complete before reprocessing")
    if status.get("parser_version") == PARSER_VERSION and (root / "reparse-audit.json").exists():
        print("This parser version is already applied; preserving the original reparse audit.")
        return
    stage = root / "reparse-stage-v2"
    stage.mkdir(exist_ok=True)
    files = sorted((root / "reports").glob("*.json"), key=lambda p: int(p.stem))
    stats, missing, gaps, rescued, changed = Counter(), [], [], [], []
    for file in files:
        old = read(file)
        rid = old["bfroReportId"]
        provenance = old.get("provenance")
        if not provenance:
            if old["status"] != "unavailable":
                raise ValueError("Missing provenance for " + str(rid))
            new = old
        else:
            raw = root / "cache" / provenance["snapshot"]
            if hashlib.sha256(raw.read_bytes()).hexdigest() != provenance["sha256"]:
                raise ValueError("Source checksum mismatch: " + str(rid))
            cached = read(raw.with_suffix(".json"))
            new = {k: v for k, v in old.items() if k not in {"proposed", "flags", "parse_error", "source_unavailable_reason", "parser_version"}}
            try:
                proposed = parse_report(cached["html"], rid)
                flags = ["coordinates_unverified", "manual_review_required"]
                flags.extend("source_field_missing:" + key for key in proposed["source_missing_fields"])
                for prior in old.get("existing", []):
                    source_state = proposed["source_fields"].get("state")
                    if source_state and source_state.casefold() != (prior.get("state") or "").casefold():
                        flags.append("published_state_differs_from_existing")
                    if proposed["sightingClass"] != prior.get("sightingClass"):
                        flags.append("classification_changed")
                new.update(status="parsed", proposed=proposed, flags=sorted(set(flags)))
                stats["followups_extracted"] += bool(proposed["follow_up"])
                stats["previous_followups_extracted"] += bool(old.get("proposed", {}).get("follow_up"))
                if proposed["source_missing_fields"]:
                    gaps.append({"id": rid, "source_url": old["url"], "missing_fields": proposed["source_missing_fields"], "field_presence": proposed["source_field_presence"]})
                previous = old.get("proposed", {})
                differences = [key for key in ("source_fields", "follow_up") if previous.get(key) != proposed[key]]
                if differences:
                    changed.append({"id": rid, "changed_fields": differences})
            except ReportUnavailable as error:
                new.update(status="unavailable", source_unavailable_reason=str(error))
            # Unexpected parse failures abort before promoting any staged records.
        new["parser_version"] = PARSER_VERSION
        stats[new["status"]] += 1
        if new["status"] == "unavailable":
            missing.append(rid)
        if old["status"] == "needs_parser_review":
            rescued.append({"id": rid, "previous_error": old["parse_error"], "new_status": new["status"],
                            "source_missing_fields": new.get("proposed", {}).get("source_missing_fields", [])})
        save(stage / file.name, new)
    if len(files) != status["reports_processed"]:
        raise ValueError("Result count does not match completed pull")
    revision = root / "revisions/parser-v1"
    if not revision.exists():
        revision.mkdir(parents=True)
        shutil.copytree(root / "reports", revision / "reports")
        for name in ("checkpoint.json", "status.json", "collection-summary.json"):
            if (root / name).exists():
                shutil.copy2(root / name, revision / name)
    for file in files:
        save(file, read(stage / file.name))
    timestamp = datetime.now(timezone.utc).isoformat()
    checkpoint = read(root / "checkpoint.json")
    checkpoint.update(parse_failures=[], missing_reports=missing, parser_version=PARSER_VERSION,
                      reparsed_at=timestamp, source_gap_ids=[row["id"] for row in gaps])
    checkpoint["status"] = "completed_with_review_items" if missing or gaps or checkpoint["missing_indexes"] else "completed"
    status.update(status=checkpoint["status"], parse_failures=0, missing_reports=len(missing),
                  source_gap_reports=len(gaps), parser_version=PARSER_VERSION, reparsed_at=timestamp)
    save(root / "checkpoint.json", checkpoint)
    save(root / "status.json", status)
    audit = {"parser_version": PARSER_VERSION, "reparsed_at": timestamp, "raw_source_hashes_verified": True,
             "stats": dict(stats), "resolved_parser_cases": rescued, "changed_records": changed,
             "unavailable_ids": missing, "source_gaps": gaps,
             "previous_version_directory": "revisions/parser-v1", "network_requests": 0}
    save(root / "reparse-audit.json", audit)
    print(json.dumps({"stats": dict(stats), "resolved_parser_cases": len(rescued), "source_gap_reports": len(gaps)}, indent=2))


if __name__ == "__main__":
    main()
