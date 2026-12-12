"""Build the source register and activity document from local provenance only.

No network requests, file modification timestamps, or wall-clock timestamps are used.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit, urlunsplit


RESEARCH_FILES = (
    "research/datasets-research.json",
    "research/social-research.json",
    "research/youtube-web-research.json",
)
BFRO = "data/analysis/bfro-refresh/full-20260914"
KMZ = "data/analysis/bfro-kmz-20260914"
UPDATE = "data/analysis/bfro-refresh/update-20261212"


class RegistryError(Exception):
    pass


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def read_json(root: Path, relative: str):
    path = root / relative
    if not path.is_file():
        raise RegistryError(f"Required provenance file is missing: {relative}")
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (ValueError, UnicodeError) as exc:
        raise RegistryError(f"Invalid JSON in {relative}: {exc}") from exc


def artifact(root: Path, relative: str, expected_hash: str | None = None):
    path = root / relative
    if not path.is_file():
        raise RegistryError(f"Required local artifact is missing: {relative}")
    sha = digest(path)
    if expected_hash and sha.lower() != expected_hash.lower():
        raise RegistryError(f"SHA-256 mismatch: {relative}; update its provenance before refreshing the register")
    return {"path": relative, "bytes": path.stat().st_size, "sha256": sha}


def entry(source_id, name, category, url=None, **extra):
    result = {
        "id": source_id, "name": name, "category": category,
        "group": "acquired" if category != "candidate" else "candidate",
        "platform": "file", "url": url, "publisher_group": None,
        "acquisition_status": "acquired", "research_checked_at": None,
        "last_source_update_at": None, "last_successful_fetch_at": None,
        "last_attempt_at": None, "last_scraped_at": None,
        "local_artifacts": [], "coverage": {}, "citations": [],
    }
    result.update(extra)
    return result


def apply_bfro_update(root, sources):
    """Keep the full crawl as separate evidence from the incremental refresh."""
    registered = {s["id"]: s for s in sources}
    reports = registered["bfro-live-reports"]
    derived = registered["bfro-reviewed-dataset"]
    kmz = registered["bfro-live-kmz"]
    reviewed = f"{UPDATE}/reviewed-dataset"
    summary = read_json(root, f"{UPDATE}/summary.json")
    manifest = read_json(root, f"{reviewed}/manifest.json")
    coverage = read_json(root, f"{reviewed}/analysis/coverage.json")
    corpus = read_json(root, f"{reviewed}/analysis/corpus-review.json")
    geometry = read_json(root, f"{UPDATE}/geometry-review.json")
    download = read_json(root, f"{UPDATE}/live-download.json")
    inputs = {p.replace("\\", "/"): h for p, h in manifest["inputs_sha256"].items()}
    for name in ("geometry-review.json", "summary.json", "fresh-reports.json"):
        path = f"{UPDATE}/{name}"
        artifact(root, path, inputs[path])
    export = artifact(root, f"{reviewed}/reports.jsonl", manifest["analysis_sha256"])
    if (coverage["dataset_sha256"] != export["sha256"] or corpus["dataset_sha256"] != export["sha256"]
            or not corpus["screening_complete"] or corpus["screened_reports"] != manifest["total"]
            or coverage["total_records"] != manifest["total"] or coverage["current"]["reports"] != manifest["current"]):
        raise RegistryError("BFRO update analysis is incomplete or belongs to another export")
    if (manifest["baseline_snapshot"] != reports["snapshot_date"] or summary["baseline"] != Path(BFRO).name
            or manifest["update_run"] != Path(UPDATE).name or summary["completed_at"][:10] != manifest["source_snapshot"]
            or summary["candidates"] != manifest["added_ids"] or summary["changed"] != manifest["revised_ids"]
            or manifest["total"] != derived["coverage"]["total_records"] + len(manifest["added_ids"])
            or summary["missing"] or summary["parsed"] != summary["targets"]
            or len(summary["parsed"]) != manifest["refetched_reports"] or geometry["totals"]["pending"]
            or sorted(r["id"] for r in geometry["reports"]) != manifest["added_ids"]):
        raise RegistryError("BFRO supplemental fetch, location review and manifest disagree")
    pages, retrieved = [], []
    for rid in summary["parsed"]:
        path = f"{UPDATE}/reports/{rid}.json"
        page = read_json(root, path)
        if page["bfroReportId"] != rid or page["status"] != "parsed":
            raise RegistryError(f"Unexpected supplemental BFRO record in {path}")
        raw = page["provenance"]
        artifact(root, f"{UPDATE}/cache/{Path(raw['snapshot']).name}", raw["sha256"])
        retrieved.append(raw["retrieved_at"])
        pages.append(artifact(root, path))

    # Existing artifact and provenance lists retain September's checksums.
    for source in (reports, derived, kmz):
        source["baseline"] = {k: source[k] for k in (
            "snapshot_date", "last_successful_fetch_at", "built_at", "transport_last_modified",
            "coverage", "completeness", "provenance_files") if k in source}
    reports.update(
        snapshot_date=manifest["source_snapshot"], last_successful_fetch_at=summary["completed_at"],
        last_scraped_at=summary["completed_at"], fetch_scope="incremental",
        local_artifacts=pages + reports["local_artifacts"],
        provenance_files=[f"{UPDATE}/summary.json"] + reports["provenance_files"],
        coverage={"target_records": len(summary["targets"]), "parsed": len(pages),
                  "added_ids": manifest["added_ids"], "revised_ids": manifest["revised_ids"],
                  "unchanged_rechecks": len(pages) - len(manifest["added_ids"]) - len(manifest["revised_ids"]),
                  "indexes_saved": summary["indexes"], "state_indexes": summary["states"],
                  "changed_county_listings": len(summary["changed_listings"]), "direct_listings": summary["direct"],
                  "retrieval_range_utc": {"first": min(retrieved), "last": max(retrieved)}},
        completeness="All targeted report pages parsed. Discovery used recent additions, listing changes, direct listings and KMZ differences.",
        caveats=["Older reports outside the target set were not fetched again. Edits on unchanged listings may be missed.",
                 "The original crawl preserves unavailable report 26767 and published field gaps."],
    )
    derived.update(
        built_at=manifest["built_at"], snapshot_date=manifest["source_snapshot"],
        local_artifacts=[export] + derived["local_artifacts"],
        provenance_files=[f"{reviewed}/manifest.json", f"{reviewed}/analysis/coverage.json",
                          f"{reviewed}/analysis/corpus-review.json", f"{UPDATE}/geometry-review.json"] + derived["provenance_files"],
        coverage={"total_records": manifest["total"], "current": coverage["current"],
                  "archived_records": coverage["archived_records"], "date_precision": coverage["date_precision"],
                  "date_basis": coverage["date_basis"], "cohort_sizes": coverage["cohort_sizes"],
                  "shared_point_reports": coverage["shared_point_reports"], "new_geometry": geometry["totals"],
                  "retrieval_range_utc": coverage["retrieval_range_utc"]},
        completeness=corpus["scope"],
    )
    if (kmz["coverage"]["report_ids"] + len(summary["kmz_added"]) - len(summary["kmz_removed"]) != summary["kmz_total"]
            or len(read_json(root, f"{UPDATE}/fresh-reports.json")) != summary["kmz_total"]):
        raise RegistryError("BFRO KMZ counts disagree with incremental discovery")
    kmz.update(
        url=download["url"], last_successful_fetch_at=download["retrieved_at"], last_scraped_at=download["retrieved_at"],
        transport_last_modified=download["last_modified"],
        local_artifacts=[artifact(root, f"{UPDATE}/AllReports-live.kmz", download["sha256"]),
                         artifact(root, f"{UPDATE}/fresh-reports.json")] + kmz["local_artifacts"],
        provenance_files=[f"{UPDATE}/live-download.json", f"{UPDATE}/summary.json"] + kmz["provenance_files"],
        coverage={"report_ids": summary["kmz_total"], "added": len(summary["kmz_added"]),
                  "changed": len(summary["kmz_changed"]), "removed": len(summary["kmz_removed"])},
    )


def acquired_sources(root):
    summary = read_json(root, f"{BFRO}/collection-summary.json")
    manifest = read_json(root, f"{BFRO}/reviewed-dataset/manifest.json")
    coverage = read_json(root, f"{BFRO}/reviewed-dataset/analysis/coverage.json")
    corpus = read_json(root, f"{BFRO}/reviewed-dataset/analysis/corpus-review.json")
    comparison = read_json(root, f"{KMZ}/comparison.json")
    live = read_json(root, f"{KMZ}/live-download.json")
    wrapper = read_json(root, f"{KMZ}/download.json")
    inventory = read_json(root, "data/references/source-inventory.json")
    derived = artifact(root, f"{BFRO}/reviewed-dataset/reports.jsonl", manifest["analysis_sha256"])
    for label, data in (("coverage", coverage), ("corpus review", corpus)):
        if data["dataset_sha256"] != derived["sha256"]:
            raise RegistryError(f"{label} does not match the current reviewed dataset")
    run = summary["run_status"]
    retrieved = coverage["retrieval_range_utc"]
    result = [entry(
        "bfro-live-reports", "BFRO report HTML and parsed source snapshot", "report_dataset",
        "https://www.bfro.net/GDB/default.asp", publisher_group="bfro", platform="web",
        last_successful_fetch_at=run["updated_at"], last_scraped_at=run["updated_at"],
        snapshot_date=manifest["source_snapshot"],
        local_artifacts=[artifact(root, f"{BFRO}/reports.jsonl")],
        provenance_files=[f"{BFRO}/collection-summary.json"],
        coverage={"target_records": summary["report_count"], "status_counts": summary["status_counts"],
                  "discovered_index_ids": run["reports_discovered"], "indexes_saved": run["indexes_saved"],
                  "pending_indexes": run["indexes_pending"], "missing_indexes": run["missing_indexes"],
                  "source_gap_reports": run["source_gap_reports"], "unavailable_ids": summary["missing_report_ids"],
                  "retrieval_range_utc": retrieved},
        completeness=summary["coverage"],
        caveats=["A complete discovered-public-ID snapshot, not all submissions, all encounters, or a current live count.",
                 "46 available reports lack an observed field and one lacks a year; report 26767 is unavailable despite HTTP 200.",
                 "Source fields and coordinates are not independently verified; snapshot predates this research review."],
    ), entry(
        "bfro-reviewed-dataset", "BFRO reviewed derived dataset", "derived_report_dataset",
        publisher_group="bfro", acquisition_status="derived_from_acquired", built_at=manifest["built_at"],
        snapshot_date=manifest["source_snapshot"], local_artifacts=[derived],
        provenance_files=[f"{BFRO}/reviewed-dataset/manifest.json", f"{BFRO}/reviewed-dataset/analysis/coverage.json",
                          f"{BFRO}/reviewed-dataset/analysis/corpus-review.json"],
        coverage={"total_records": manifest["total"], "current": coverage["current"],
                  "archived_records": coverage["archived_records"], "date_precision": coverage["date_precision"],
                  "date_basis": coverage["date_basis"], "cohort_sizes": coverage["cohort_sizes"],
                  "shared_point_reports": coverage["shared_point_reports"]},
        completeness=corpus["scope"],
        caveats=["Derived from the BFRO snapshot; never add its count to the source count.",
                 "All-record screening is not independent verification of every narrative.",
                 "Report IDs and account groups are not unique incidents. Missing, conflicting and multi-incident values remain explicit."],
    ), entry(
        "bfro-live-kmz", "BFRO live KMZ placemarks", "map_dataset", live["Url"], publisher_group="bfro", platform="web",
        last_successful_fetch_at=live["RetrievedAt"], last_scraped_at=live["RetrievedAt"],
        local_artifacts=[artifact(root, f"{KMZ}/AllReports-live.kmz", live["SHA256"]),
                         artifact(root, f"{KMZ}/fresh-reports.json")],
        provenance_files=[f"{KMZ}/live-download.json", f"{KMZ}/comparison.json"],
        coverage={"report_ids": comparison["fresh_kmz_reports"],
                  "index_ids_absent": len(comparison["live_index_ids_absent_from_fresh_kmz"]),
                  "kmz_ids_absent_from_index": len(comparison["fresh_kmz_ids_absent_from_live_indexes"]),
                  "date_conflicts": len(comparison["live_vs_kmz_date_conflicts"])},
        transport_last_modified=live["LastModified"],
        completeness="Snapshot of the official map feed; not a complete BFRO report inventory.",
        caveats=["Last-Modified matches retrieval time and does not establish per-report update dates.",
                 "Approximate or invalid geometry and noon-UTC timestamps require review; these are not verified encounter coordinates/times."],
    ), entry(
        "bfro-kmz-networklink", "BFRO KMZ NetworkLink wrapper", "map_link", wrapper["Url"], publisher_group="bfro", platform="web",
        last_successful_fetch_at=wrapper["RetrievedAt"], last_scraped_at=wrapper["RetrievedAt"],
        transport_last_modified=wrapper["LastModified"],
        local_artifacts=[artifact(root, f"{KMZ}/AllReports.kmz", wrapper["SHA256"])],
        provenance_files=[f"{KMZ}/download.json"],
        completeness="584-byte NetworkLink wrapper, not a report dataset.",
        caveats=["The wrapper's 2018 HTTP modification date is not the live feed's report freshness."],
    )]
    if (root / UPDATE / "summary.json").is_file():
        apply_bfro_update(root, result)
    specs = [
        ("bfro-legacy-json", "Legacy BFRO state-map JSON", "legacy_report_dataset", "BFRO-reports-states-map.json"),
        ("bfro-legacy-kml", "Legacy BFRO KML", "legacy_map_dataset", "BFRO-All-Reports.kml"),
        ("bobbie-short-catalog", "Bobbie Short sighting catalog", "historical_report_dataset", "Bobbie-Short-sightings-catalog.json"),
        ("us-state-polygons", "US state polygons map", "geographic_reference", "US-States-Polygons-Map.json"),
        ("us-state-boundaries", "US state boundary records", "geographic_reference", "us-state-boundaries.json"),
    ]
    for sid, name, category, filename in specs:
        relative = f"data/{filename}"
        a = artifact(root, relative)
        count = None
        if filename.endswith(".json"):
            value = read_json(root, relative)
            count = sum(len(v) for v in value.values()) if sid == "bfro-legacy-json" else len(value)
        elif sid == "bfro-legacy-kml":
            count = comparison["old_kml_reports"]
        result.append(entry(sid, name, category,
            publisher_group="bfro" if sid.startswith("bfro") else None,
            local_artifacts=[a], coverage={"records": count, "unit": "report records" if "report" in category or sid == "bfro-legacy-kml" else "state/district records"},
            provenance_files=[relative],
            completeness="Local legacy artifact preserved; original collection completeness and acquisition/update dates are not recorded.",
            caveats=["Local file modification time is not source update or scrape time."] +
                    (["Overlaps refreshed BFRO data; use as provenance rather than additional sightings."] if sid.startswith("bfro") else []) +
                    (["353 parsed records; source PDF/page references are retained, but completeness of the original catalogs is unverified."] if sid == "bobbie-short-catalog" else [])))
        if sid == "bobbie-short-catalog":
            audit_path = "research/bobbie-short-completeness-audit.json"
            audit = read_json(root, audit_path)
            if audit["catalog_sha256"] != a["sha256"]:
                raise RegistryError("Bobbie Short catalog changed after its completeness audit; re-audit before refreshing the register")
            for source_pdf in audit["pdfs"]:
                artifact(root, source_pdf["path"], source_pdf["sha256"])
            result[-1].update({
                "category": "legacy_text_extraction",
                "quality_status": "incomplete_requires_rebuild",
                "local_audit_at": audit["audited_at"],
                "quality_audit": {"path": audit_path, "report": "docs/bobbie-short-completeness-audit.md",
                                  "verdict": audit["verdict"]},
                "coverage": {"records": count, "unit": "extraction chunks, not validated incidents",
                             "audited_pdf_pages": audit["scope"]["pdf_pages_screened"]},
                "completeness": audit["conclusion"],
                "provenance_files": [relative, audit_path],
                "caveats": [
                    "Known omitted accounts/passages, merged and repeated accounts, and non-report material.",
                    "Inherited dates, geography and other attributes can come from unrelated text in the same chunk.",
                    "High extractable-text preservation is not incident completeness; image-only details require review.",
                    "Local audit date does not establish the original extraction or source update date.",
                ],
            })
    bobbie_manifest_path = "data/analysis/bobbie-short-rebuild/manifest.json"
    if (root / bobbie_manifest_path).is_file():
        rebuilt = read_json(root, bobbie_manifest_path)
        bobbie_validation_path = "research/bobbie-rebuild-validation.json"
        bobbie_validation = read_json(root, bobbie_validation_path)
        if bobbie_validation["catalog_sha256"] != rebuilt["catalog_sha256"] or bobbie_validation["failed"]:
            raise RegistryError("Bobbie Short rebuild regression checks are stale or failed")
        if not rebuilt["validation"]["source_coverage_complete"] or rebuilt["counts"]["unclassified_units"]:
            raise RegistryError("Bobbie Short rebuilt catalog has incomplete source accounting")
        for document in rebuilt["source_documents"]:
            artifact(root, document["path"], document["sha256"])
        for review in rebuilt["reviews"]:
            artifact(root, review["path"], review["sha256"])
        rebuilt_artifacts = [artifact(root, a["path"], a["sha256"]) for a in rebuilt["artifacts"]]
        original = next(s for s in result if s["id"] == "bobbie-short-catalog")
        if original["local_artifacts"][0]["sha256"] != rebuilt["legacy_catalog"]["sha256"]:
            raise RegistryError("Rebuilt Bobbie catalog references a different legacy input")
        original["superseded_by"] = "bobbie-short-reviewed-accounts"
        original["caveats"].append("Preserved as legacy provenance; use bobbie-short-reviewed-accounts for the rebuilt account catalog.")
        result.append(entry("bobbie-short-reviewed-accounts", "Bobbie Short reviewed source accounts", "derived_account_catalog",
            built_at=rebuilt["built_at"], quality_status="reviewed_source_accounts",
            parent_source_id="bobbie-short-catalog", local_artifacts=rebuilt_artifacts,
            provenance_files=[bobbie_manifest_path, bobbie_validation_path] + [r["path"] for r in rebuilt["reviews"]],
            coverage={"records": rebuilt["counts"]["source_accounts"], "unit": "source accounts, not unique verified incidents",
                      "source_pages": rebuilt["counts"]["source_pages"], "source_units": rebuilt["counts"]["source_units"],
                      "by_account_type": rebuilt["counts"]["by_account_type"],
                      "by_incident_scope": rebuilt["counts"]["by_incident_scope"],
                      "unclassified_units": rebuilt["counts"]["unclassified_units"]},
            completeness="Reviewed account segmentation of the two hash-pinned local PDFs, with all extracted source units accounted for. Not a complete website archive or a census of unique events.",
            caveats=rebuilt["limitations"]))
    files = inventory["files"]
    # Drive identifiers can grant access to link-shared files. Keep them in
    # the ignored inventory. Use stable hashes so renamed copies keep their IDs.
    result.append(entry("drive-mapping-sasquatch", "Mapping Sasquatch Drive reference bundle", "reference_bundle",
        platform="google_drive", copied_on=inventory["copied_on"], last_successful_fetch_at=inventory["copied_on"],
        last_successful_fetch_precision="day", provenance_files=["data/references/source-inventory.json"],
        coverage={"files": len(files), "bytes": sum(f["local_size_bytes"] for f in files),
                  "mime_types": dict(sorted(Counter(f["source_mime_type"] for f in files).items()))},
        completeness="All locally inventoried files preserved and hash-checked; current remote folder contents were not re-enumerated.",
        caveats=["Mixed references, media and project assets; not one report dataset per file.",
                 "Google Docs were exported as plain text; formatting and other non-text content are not preserved.",
                 "One Reddit-post text export is only three bytes; bigfoot.png and x-header.png are byte-identical."]
    ))
    for item in files:
        sid = "drive-file-" + hashlib.sha256(item["drive_id"].encode("utf-8")).hexdigest()
        a = artifact(root, "data/references/" + item["path"], item["sha256"])
        public_record = {key: item[key] for key in (
            "path", "source_mime_type", "source_size_bytes", "source_modified_time",
            "export_mime_type", "local_size_bytes", "sha256",
        ) if key in item}
        result.append(entry(sid, item["path"], "reference_file", group="reference_files", platform="google_drive",
            parent_source_id="drive-mapping-sasquatch", copied_on=inventory["copied_on"],
            last_successful_fetch_at=inventory["copied_on"], last_successful_fetch_precision="day",
            last_source_update_at=item["source_modified_time"], source_update_basis="Drive file modification timestamp; not publication or event date",
            local_artifacts=[a], provenance_files=["data/references/source-inventory.json"],
            inventory_record=public_record, completeness="Local copy matches inventory hash; content-level report extraction is not established."))
    return result


def canonical_url(url):
    if not url:
        return None
    parts = urlsplit(url)
    return urlunsplit(("https", parts.netloc.lower().removeprefix("www."), parts.path.rstrip("/"), parts.query, ""))


def platform_for(row):
    kind = row.get("kind", row.get("type", row.get("source_type", ""))).lower()
    if "youtube" in kind:
        return "youtube"
    if kind.startswith("x_"):
        return "x"
    if "reddit" in kind:
        return "reddit"
    return "web"


def citations_for(row):
    citations = list(row.get("citations", []))
    for field in ("citation", "identity_evidence", "report_example", "rules_evidence", "activity_citation"):
        if row.get(field):
            citations.append({"url": row[field], "supports": field})
    return citations


def research_sources(root):
    sources, contexts, identities = [], {}, {}
    for relative in RESEARCH_FILES:
        data = read_json(root, relative)
        checked = data.get("research_date", data.get("reviewed_at", data.get("researched_on")))
        if not checked:
            raise RegistryError(f"Missing research date: {relative}")
        contexts[relative] = {k: v for k, v in data.items() if k not in ("sources", "deferred", "additional_candidates")}
        for section in ("sources", "deferred", "additional_candidates"):
            for row in data.get(section, []):
                sid = row.get("id") or "candidate-" + re.sub(r"[^a-z0-9]+", "-", row["name"].lower()).strip("-")
                platform = platform_for(row)
                observation = {"research_file": relative, "section": section, "details": row}
                identity = (platform, canonical_url(row.get("url")))
                if identity[1] and identity in identities:
                    prior = identities[identity]
                    prior["research_observations"].append(observation)
                    prior["research_files"].append(relative)
                    prior["citations"].extend(citations_for(row))
                    prior.setdefault("aliases", []).append(sid)
                    continue
                source = entry(sid, row["name"], "candidate", row.get("url"),
                    group="deferred" if section == "deferred" else "candidate", platform=platform,
                    publisher_group=row.get("publisher_group"), priority=row.get("priority"),
                    acquisition_status=row.get("status", row.get("acquisition_status", "researched_not_acquired")),
                    research_checked_at=row.get("last_checked_at", row.get("last_checked", checked)),
                    last_source_update_at=row.get("last_source_update"),
                    source_update_basis=row.get("freshness_evidence") if row.get("last_source_update") else None,
                    publication_observed=row.get("publication_observed"),
                    completeness=row.get("completeness", "Public completeness not established"),
                    coverage={"description": row.get("coverage")},
                    research_file=relative, research_files=[relative], research_observations=[observation],
                    citations=citations_for(row))
                if platform == "youtube":
                    source.update(channel_id=row.get("channel_id"), handle=row.get("handle"))
                if platform == "x":
                    source["handle"] = row.get("handle")
                for key in ("aliases", "related_urls", "identity_status", "transport", "feed_url", "blog_id"):
                    if row.get(key):
                        source[key] = list(row[key]) if key == "aliases" else row[key]
                sources.append(source)
                identities[identity] = source
    return sources, contexts


def first_present(state, names):
    return next((state[k] for k in names if state.get(k) is not None), None)


def overlay_runtime(root, sources):
    consumed = []
    for source in sources:
        sid = source["id"]
        if not re.fullmatch(r"[A-Za-z0-9_-]+", sid):
            raise RegistryError(f"Unsafe source ID: {sid}")
        relative = f"data/ingest/{sid}/state.json"
        if not (root / relative).exists():
            continue
        state = read_json(root, relative)
        if state.get("source_id", sid) != sid:
            raise RegistryError(f"Runtime source ID mismatch: {relative}")
        # Leave cursors, raw errors and the per-item cache in local storage.
        coverage = state.get("coverage") or {}
        if not isinstance(coverage, dict):
            raise RegistryError(f"Invalid runtime coverage: {relative}")
        feed = coverage.get("mode") in ("youtube_atom", "web_atom")
        if feed:
            expected = source.get("channel_id" if source["platform"] == "youtube" else "blog_id")
            identity = state.get("resolved_identity") or {}
            if (not expected or identity.get("account_id") != expected or
                    coverage["mode"] != source["platform"] + "_atom"):
                raise RegistryError(f"Feed identity mismatch: {relative}")
        source["runtime_coverage"] = {key: coverage[key] for key in (
            "mode", "archive_complete", "pages_fetched", "items_observed", "possible_gap",
            "baseline", "newest_publication", "scan_capped", "pagination_remaining",
        ) if key in coverage}
        source["runtime_state_file"] = relative
        source["last_attempt_at"] = first_present(state, ("last_attempt_at", "last_attempt", "last_run_at", "attempted_at"))
        success = first_present(state, ("last_successful_fetch_at", "last_success_at", "last_successful_scrape_at", "last_scraped_at", "last_success", "last_successful_run_at"))
        if success:
            source["last_successful_fetch_at"] = success
            source["last_scraped_at"] = success
            source["acquisition_status"] = "partial_feed_ingestion" if feed else "partial_api_ingestion"
        source["runtime_status"] = first_present(state, ("status", "last_status"))
        consumed.append(relative)
    known = set(consumed)
    unexpected = sorted(p.relative_to(root).as_posix() for p in (root / "data/ingest").glob("*/state.json") if p.relative_to(root).as_posix() not in known)
    return consumed, unexpected


def build_registry(root):
    acquired = acquired_sources(root)
    candidates, contexts = research_sources(root)
    sources = acquired + candidates
    ids = [s["id"] for s in sources]
    if len(ids) != len(set(ids)):
        raise RegistryError("Duplicate source IDs in register")
    runtime_files, unexpected = overlay_runtime(root, sources)
    sources.sort(key=lambda s: (s["group"], s["platform"], s["id"]))
    provenance = set(RESEARCH_FILES) | set(runtime_files)
    for s in acquired:
        provenance.update(s.get("provenance_files", []))
    return {
        "schema_version": 1,
        "research_checked_at": max(s["research_checked_at"] for s in candidates),
        "generated_by": "python scripts/update_source_registry.py",
        "definitions": {
            "research_checked_at": "Research verification date; never a scrape date.",
            "last_source_update_at": "Explicit source update metadata only; unknown stays null. Drive modification dates are qualified separately.",
            "publication_observed": "A sampled item publication date; not necessarily newest or the encounter date.",
            "last_successful_fetch_at": "Recorded acquisition or successful feed or API run. Day-only copies retain day precision.",
            "runtime_coverage": "Latest bounded scan. newest_publication is the newest item in that window. Full archive coverage and event dates remain separate.",
            "complete": "All records within an explicit public-source snapshot scope, not all sightings or independently verified events.",
            "null": "Unknown or never collected; consult acquisition_status and provenance.",
        },
        "counts": {"total": len(sources), "by_group": dict(sorted(Counter(s["group"] for s in sources).items())),
                   "by_platform": dict(sorted(Counter(s["platform"] for s in sources).items()))},
        "input_files": [artifact(root, p) for p in sorted(provenance)],
        "unregistered_runtime_states": unexpected,
        "research_context": contexts,
        "sources": sources,
    }


def cell(value):
    return str(value).replace("|", "\\|").replace("\n", " ")


def source_link(source):
    target = source.get("url")
    if not target and source.get("local_artifacts"):
        target = "../" + source["local_artifacts"][0]["path"]
    name = source["name"]
    if source["platform"] in ("youtube", "x", "reddit"):
        name += " (" + {"youtube": "YouTube", "x": "X", "reddit": "Reddit"}[source["platform"]] + ")"
    return f"[{cell(name)}](<{target}>)" if target else cell(name)


def display_status(source):
    status = source.get("runtime_status") or source["acquisition_status"]
    if source.get("fetch_scope") == "incremental":
        return "Incremental update"
    if source.get("superseded_by"):
        return "Legacy (superseded)"
    if source.get("quality_status") == "incomplete_requires_rebuild":
        return "Needs rebuilding"
    if source.get("runtime_status") in ("error", "failed", "failure"):
        return "Fetch failed"
    if source.get("built_at"):
        return "Derived"
    if source["acquisition_status"] == "partial_feed_ingestion":
        coverage = source["runtime_coverage"]
        result = f"Recent feed ({coverage.get('items_observed', 'unknown')} items)"
        return result + (", possible gap" if coverage.get("possible_gap") else "")
    if source["acquisition_status"] == "partial_api_ingestion":
        return "Partial fetch"
    if "approval" in status:
        return "Approval required"
    if source["group"] == "deferred":
        return "Deferred"
    if source.get("identity_status") == "historical_publisher_link_current_ownership_unverified":
        return "Historical link only"
    if "provisional" in source["id"] or "verification" in (source.get("priority") or ""):
        return "Unverified"
    return "Acquired" if source["group"] in ("acquired", "reference_files") else "Not collected"


def display_date(value):
    if value and "T" in value and (value.endswith("Z") or value.endswith("+00:00")):
        return value[:10] + " " + value[11:16] + " UTC"
    return value


def render_activity(registry):
    lines = ["# Data source activity", "",
             "Acquisition dates and known source updates for the sightings source register. Research verification is separate from ingestion; sampled publication dates are retained in the register and are not treated as latest updates.", "",
             "[Source assessment and ingestion plan](data-sources.md) · [Machine-readable register](../config/source-registry.json)", "",
             f"Most recent research check was **{registry['research_checked_at']}**. Refresh from local provenance with `python scripts/update_source_registry.py`. Use `--check` to verify generated files without writing.", "",
             "Timestamps are shown to minute precision in UTC; full values remain in the register. Day-only dates indicate the precision recorded by the source. **Unknown** means no reliable update date. **Not collected** means no successful ingestion is recorded. Upstream checked records the research check, not the local inventory audit. Derived outputs are not separate acquisitions.", ""]
    for group, heading in (("acquired", "Acquired datasets and reference bundle"), ("candidate", "Candidate report archives and streams"), ("deferred", "Deferred sources")):
        lines += [f"## {heading}", "", "| Source | Upstream checked | Source update | Last successful fetch | Status |", "| --- | --- | --- | --- | --- |"]
        for s in registry["sources"]:
            if s["group"] != group:
                continue
            status = display_status(s)
            fetch = s["last_successful_fetch_at"] or ("Not applicable" if s.get("built_at") else "Not collected" if group != "acquired" else "Unknown")
            lines.append("| " + " | ".join([source_link(s), cell(s["research_checked_at"] or "Not checked"), cell(display_date(s["last_source_update_at"]) or "Unknown"), cell(display_date(fetch)), cell(status)]) + " |")
        lines.append("")
        if group == "candidate":
            feeds = [s for s in registry["sources"] if s["acquisition_status"] == "partial_feed_ingestion"]
            if feeds:
                lines += ["### Recent feed windows", "",
                          "These counts describe publication metadata and links. One report can appear in several places. The newest item observed dates a publication and does not establish an encounter date or complete archive coverage.", "",
                          "| Feed | Newest publication observed |", "| --- | --- |"]
                for s in feeds:
                    latest = s["runtime_coverage"].get("newest_publication")
                    lines.append(f"| [{cell(s['name'])}](<{s['feed_url']}>) | {cell(display_date(latest) or 'Unknown')} |")
                lines.append("")
        if group == "acquired":
            bfro = {s["id"]: s for s in registry["sources"] if s["id"].startswith("bfro-")}
            reports = bfro.get("bfro-live-reports", {})
            if reports.get("fetch_scope") == "incremental":
                base, delta = reports["baseline"], reports["coverage"]
                latest = bfro["bfro-reviewed-dataset"]
                totals = latest["coverage"]
                feed = bfro["bfro-live-kmz"]
                kmz = feed["coverage"]
                lines += [
                    "### BFRO update", "",
                    f"The [full crawl](<../{base['provenance_files'][0]}>) started on {base['snapshot_date']} and collected {base['coverage']['target_records']:,} report IDs. "
                    f"The [incremental fetch](<../{reports['provenance_files'][0]}>) on {reports['snapshot_date']} checked {delta['indexes_saved']} index pages and fetched {delta['parsed']} report pages. "
                    f"It added {len(delta['added_ids'])} reports, updated {len(delta['revised_ids'])} existing records and found {delta['unchanged_rechecks']} unchanged. Older pages outside that selection were not fetched again.", "",
                    f"The [reviewed export](<../{latest['local_artifacts'][0]['path']}>) was built {display_date(latest['built_at'])}. "
                    f"It contains {totals['total_records']:,} IDs, including {totals['current']['reports']:,} current records and {totals['archived_records']} archived. "
                    f"Of these, {totals['current']['with_point']:,} have usable map points. See the [coverage analysis](<../{latest['provenance_files'][1]}>).", "",
                    f"The [live KMZ](<../{feed['local_artifacts'][0]['path']}>) contains {kmz['report_ids']:,} report IDs. "
                    f"Compared with {feed['baseline']['coverage']['report_ids']:,} in the earlier map, {kmz['added']} were added, {kmz['changed']} changed and {kmz['removed']} were removed. "
                    "These are map feed changes. A report can appear in the source archive without a map point.", "",
                    "### Other local processing", "",
                ]
            for s in registry["sources"]:
                if s["id"] == "bfro-reviewed-dataset" and "baseline" in s:
                    continue
                if s.get("built_at"):
                    source_date = f"its source snapshot date is {s['snapshot_date']}" if s.get("snapshot_date") else "this was a local rebuild, not a new source fetch"
                    lines += [f"{source_link(s)} was built {display_date(s['built_at'])}; {source_date}.", ""]
                if s.get("quality_audit"):
                    report = Path(s["quality_audit"]["report"]).name
                    lines += [f"{source_link(s)} failed its local completeness audit on {s['local_audit_at']}. See the [audit findings]({report}); this is not a new scrape date.", ""]
    lines += ["## Individual Drive files", "",
              "These are reference files, media and project assets. A file count is not a sighting count. Source modification is Drive metadata; copied-on is the local acquisition date. All listed local hashes match the acquisition inventory.", "",
              "| Local file | Copied on | Source modified | Bytes |", "| --- | --- | --- | ---: |"]
    drive_files = sorted((s for s in registry["sources"] if s["group"] == "reference_files"), key=lambda s: s["inventory_record"]["path"].casefold())
    for s in drive_files:
        a = s["local_artifacts"][0]
        lines.append(f"| {source_link(s)} | {s['copied_on']} | {display_date(s['last_source_update_at'])} | {a['bytes']:,} |")
    lines += ["", "The JSON register retains a file hash and a stable, hashed source ID for each entry. Original Drive links and identifiers remain in the local inventory. Copying a file does not establish media ownership or completeness.", ""]
    if registry["unregistered_runtime_states"]:
        lines += ["## Unregistered ingestion state", "", "These state files do not yet match a source ID in the register:", ""]
        lines += [f"- `{p}`" for p in registry["unregistered_runtime_states"]]
        lines.append("")
    return "\n".join(lines)


def check_private_sources(root, outputs):
    """Catch accidental Drive link or ID disclosure before writing either output."""
    inventory = read_json(root, "data/references/source-inventory.json")
    folder = urlsplit(inventory["source_folder_url"]).path.rstrip("/").split("/")[-1]
    private = [folder, *(item["drive_id"] for item in inventory["files"])]
    for path, text in outputs.items():
        if ("drive.google.com/" in text or "docs.google.com/" in text or
                any(value and value in text for value in private)):
            raise RegistryError(f"Private Drive reference detected in {path.name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--check", action="store_true", help="Fail if generated files differ; write nothing")
    args = parser.parse_args()
    root = args.root.resolve()
    try:
        registry = build_registry(root)
        outputs = {
            root / "config/source-registry.json": json.dumps(registry, indent=2, ensure_ascii=False) + "\n",
            root / "docs/source-activity.md": render_activity(registry),
        }
        check_private_sources(root, outputs)
        changed = []
        for path, text in outputs.items():
            old = path.read_text(encoding="utf-8") if path.exists() else None
            if old != text:
                changed.append(path.relative_to(root).as_posix())
                if not args.check:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(text, encoding="utf-8", newline="\n")
        result = {"sources": registry["counts"]["total"], "counts": registry["counts"], "changed": changed, "check": args.check}
        print(json.dumps(result))
        return 1 if args.check and changed else 0
    except (RegistryError, OSError, KeyError, TypeError) as exc:
        print(f"Source register failed: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
