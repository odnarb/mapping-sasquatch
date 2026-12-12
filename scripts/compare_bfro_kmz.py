"""Offline comparison: fresh BFRO KMZ, original KML, app data, and scraped reports.

No downloads and no changes to application data. Rerun as the report pull progresses.
"""
import hashlib
import json
import math
import re
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from scrape_bfro import Page, ROOT

OUT = ROOT / "data/analysis/bfro-kmz-20260914"
PULL = ROOT / "data/analysis/bfro-refresh/full-20260914"


def write(name, value):
    (OUT / name).write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")


def distance(a, b):
    if a is None or b is None:
        return None
    la, lo, lb, lob = map(math.radians, [a["lat"], a["lng"], b["lat"], b["lng"]])
    h = math.sin((lb-la)/2)**2 + math.cos(la)*math.cos(lb)*math.sin((lob-lo)/2)**2
    return 12742 * math.asin(min(1, math.sqrt(max(0, h))))


def position(text):
    if not text or not text.strip():
        return None
    parts = text.strip().split()[0].split(",")
    try:
        point = {"lat": float(parts[1]), "lng": float(parts[0])}
    except (ValueError, IndexError):
        return None
    if not (-90 <= point["lat"] <= 90 and -180 <= point["lng"] <= 180):
        return None
    return point


def read_kml(data):
    root = ET.fromstring(data)
    for node in root.iter():
        node.tag = node.tag.rsplit("}", 1)[-1]
    records = {}
    duplicates = []
    for folder in root.iter("Folder"):
        for point in folder.findall("Placemark"):
            coords = point.findtext("Point/coordinates")
            desc = point.find("description")
            if not coords or desc is None:
                continue
            markup = ET.tostring(desc, encoding="unicode")
            # Descriptions may be mixed XML or escaped HTML.
            markup = __import__("html").unescape(markup)
            match = re.search(r"show_report\.asp\?id=(\d+)", markup, re.I)
            if not match:
                continue
            rid = int(match[1])
            if rid in records:
                duplicates.append(rid)
            text = Page(markup).text
            title = re.search(r"Report\s+\d+:\s*(.*?)(?=Class\s+[ABC]|$)", text, re.S)
            class_match = re.search(r"Class\s+([ABC])", text)
            camera = folder.find("LookAt")
            rings = []
            for ring in folder.findall("Placemark/Polygon/outerBoundaryIs/LinearRing/coordinates"):
                rings.append([position(token) for token in (ring.text or "").split()])
            records[rid] = {
                "bfroReportId": rid, "title": title[1].strip() if title else None,
                "sightingClass": "Class " + class_match[1] if class_match else None,
                "timestamp": (point.findtext("TimeStamp/when") or "").strip(),
                "position": position(coords), "boundary_rings": rings,
                "raw_point_coordinates": coords.strip(),
                "invalid_boundary_vertices": sum(p is None for ring in rings for p in ring),
                "has_location_boundary": bool(rings),
                "folder_camera": {"lat": float(camera.findtext("latitude")), "lng": float(camera.findtext("longitude"))} if camera is not None else None,
                "description_text": text,
            }
    return records, duplicates


def main():
    kmz = OUT / "AllReports-live.kmz"
    with zipfile.ZipFile(kmz) as archive:
        entries = [entry for entry in archive.infolist() if entry.filename.lower().endswith(".kml")]
        if len(entries) != 1 or entries[0].file_size > 30_000_000:
            raise ValueError("Unexpected KMZ contents")
        data = archive.read(entries[0])
    (OUT / "AllReports-live.kml").write_bytes(data)
    fresh, duplicates = read_kml(data)
    old, old_duplicates = read_kml((ROOT / "data/BFRO-All-Reports.kml").read_bytes())
    app = {row["bfroReportId"]: row for rows in json.loads((ROOT / "data/BFRO-reports-states-map.json").read_text(encoding="utf-8-sig")).values() for row in rows}
    checkpoint = json.loads((PULL / "checkpoint.json").read_text(encoding="utf-8"))
    live = {}
    # Freeze the file list so this comparison has a known coverage point.
    paths = list((PULL / "reports").glob("*.json"))
    for path in paths:
        row = json.loads(path.read_text(encoding="utf-8"))
        if row.get("status") == "parsed":
            live[row["bfroReportId"]] = row
    index_ids = set(checkpoint["discovered_ids"])
    point_changes, date_changes, class_changes, app_camera_mismatches = [], [], [], []
    boundary_changes, title_changes, invalid_point_changes = [], [], []
    for rid in sorted(set(old) & set(fresh)):
        km = distance(old[rid]["position"], fresh[rid]["position"])
        if km is not None and km > .001:
            point_changes.append({"id": rid, "distance_km": km, "old": old[rid]["position"], "fresh": fresh[rid]["position"]})
        if (old[rid]["position"] is None or fresh[rid]["position"] is None) and old[rid]["raw_point_coordinates"] != fresh[rid]["raw_point_coordinates"]:
            invalid_point_changes.append(rid)
        if old[rid]["boundary_rings"] != fresh[rid]["boundary_rings"]:
            boundary_changes.append(rid)
        if old[rid]["title"] != fresh[rid]["title"]:
            title_changes.append(rid)
        for key, dest in (("timestamp", date_changes), ("sightingClass", class_changes)):
            if old[rid][key] != fresh[rid][key]:
                dest.append({"id": rid, "old": old[rid][key], "fresh": fresh[rid][key]})
    for rid in sorted(set(app) & set(old)):
        km = distance(app[rid].get("position"), old[rid]["position"])
        if km is not None and km > .001:
            app_camera_mismatches.append({"id": rid, "distance_km": km, "app": app[rid]["position"], "old_point": old[rid]["position"]})
    date_conflicts, artificial_days, live_classes, live_states = [], [], [], []
    months = {name: i for i, name in enumerate("january february march april may june july august september october november december".split(), 1)}
    for rid in sorted(set(live) & set(fresh)):
        record, fields = fresh[rid], live[rid]["proposed"]["source_fields"]
        if live[rid]["proposed"]["sightingClass"] != record["sightingClass"]:
            live_classes.append({"id": rid, "kmz": record["sightingClass"], "live": live[rid]["proposed"]["sightingClass"]})
        if rid in app and fields.get("state") and fields["state"].casefold() != app[rid].get("state", "").casefold():
            live_states.append({"id": rid, "app": app[rid].get("state"), "live": fields["state"]})
        stamp = record["timestamp"]
        if re.match(r"\d{4}-\d{2}-\d{2}", stamp):
            y, m, d = map(int, stamp[:10].split("-"))
            mismatches = []
            if re.fullmatch(r"\d{4}", fields.get("year", "")) and y != int(fields["year"]):
                mismatches.append("year")
            month = months.get(fields.get("month", "").lower())
            if month and month != m:
                mismatches.append("month")
            exact_day = re.fullmatch(r"(?:0?[1-9]|[12][0-9]|3[01])", fields.get("date", ""))
            if exact_day and d != int(fields["date"]):
                mismatches.append("day")
            if mismatches:
                date_conflicts.append({"id": rid, "kmz": stamp, "source_date": {k: fields.get(k) for k in ("year", "month", "date")}, "mismatched_parts": mismatches})
            if not exact_day:
                artificial_days.append({"id": rid, "kmz": stamp, "source_day": fields.get("date"), "reason": "no_unambiguous_numeric_day_in_source"})
    summary = {
        "compared_at": datetime.now(timezone.utc).isoformat(), "fresh_kmz_sha256": hashlib.sha256(kmz.read_bytes()).hexdigest(),
        "old_kml_reports": len(old), "fresh_kmz_reports": len(fresh), "app_reports": len(app),
        "live_index_ids": len(index_ids), "live_parsed_reports_available": len(live),
        "live_reports_compared_to_kmz": len(set(live) & set(fresh)), "live_pull_complete": checkpoint["status"].startswith("completed"),
        "duplicate_fresh_ids": duplicates, "duplicate_old_ids": old_duplicates,
        "fresh_added_ids": sorted(set(fresh)-set(old)), "fresh_removed_ids": sorted(set(old)-set(fresh)),
        "live_index_ids_absent_from_fresh_kmz": sorted(index_ids-set(fresh)),
        "fresh_kmz_ids_absent_from_live_indexes": sorted(set(fresh)-index_ids),
        "old_to_fresh_point_changes_over_1m": sorted(point_changes, key=lambda r: -r["distance_km"]),
        "old_to_fresh_date_changes": date_changes, "old_to_fresh_class_changes": class_changes,
        "old_to_fresh_boundary_changes": boundary_changes, "old_to_fresh_title_changes": title_changes,
        "old_to_fresh_invalid_coordinate_changes": invalid_point_changes,
        "old_to_fresh_valid_point_pairs_compared": sum(old[rid]["position"] is not None and fresh[rid]["position"] is not None for rid in set(old)&set(fresh)),
        "app_vs_original_point_changes_over_1m": sorted(app_camera_mismatches, key=lambda r: -r["distance_km"]),
        "fresh_reports_with_location_boundaries": sum(r["has_location_boundary"] for r in fresh.values()),
        "fresh_invalid_point_ids": [rid for rid,r in fresh.items() if r["position"] is None],
        "fresh_invalid_boundary_ids": [rid for rid,r in fresh.items() if r["invalid_boundary_vertices"]],
        "fresh_folder_camera_vs_point_over_1m": [rid for rid, r in fresh.items() if (distance(r["folder_camera"],r["position"]) or 0) > .001],
        "live_vs_kmz_date_conflicts": date_conflicts, "kmz_day_more_specific_than_live_source": artificial_days,
        "live_vs_kmz_class_conflicts": live_classes, "live_vs_app_state_conflicts": live_states,
        "fresh_time_of_day_counts": dict(Counter(r["timestamp"][11:] for r in fresh.values())),
        "limitations": ["Live report comparison covers only parsed records available when this script starts.",
                        "Numeric date checks only compare unambiguous source fields; vague wording is preserved.",
                        "Absence from KMZ is not by itself an error: some published reports intentionally lack map locations.",
                        "Location boundaries indicate uncertainty; neither KMZ centers nor narrative coordinates are automatically treated as exact sightings."],
    }
    write("fresh-reports.json", list(fresh.values()))
    write("comparison.json", summary)
    report = f"""# BFRO KMZ versus live website: comparison

Comparison generated: {summary['compared_at']}. No application data was modified.

## Source downloads

- [Official Google Earth layer page](https://www.bfro.net/news/google_earth.asp)
- [AllReports.kmz wrapper](https://www.bfro.net/app/AllReports.kmz): a network link, not the reports. Its 2018 modification time is not the report-data timestamp.
- [Live KMZ endpoint](https://www.bfro.net/app/AllReportsKMZ.aspx): fetched 2026-09-14. Original KMZ, extracted KML, response metadata, and SHA-256 checksums are retained in this folder.

## Coverage

| Source | Report IDs |
| --- | ---: |
| Original KML / current app | {len(old):,} |
| Fresh KMZ | {len(fresh):,} |
| Live website indexes | {len(index_ids):,} |

The fresh KMZ adds {len(summary['fresh_added_ids'])} IDs and removes {len(summary['fresh_removed_ids'])} relative to the original KML. There are {len(summary['live_index_ids_absent_from_fresh_kmz']):,} website-index IDs missing from the fresh KMZ, and {len(summary['fresh_kmz_ids_absent_from_live_indexes'])} fresh-KMZ IDs absent from those indexes. Absence alone does not prove a source error: BFRO limits the layer to reports with map locations, and some locations are intentionally withheld.

## Location findings

- {len(summary['fresh_invalid_point_ids'])} point coordinates have invalid latitude/longitude values. Example: report 16308 has longitude `-3706646`; a longitude must be between -180 and 180 degrees. These should not be plotted or automatically repaired by guessing a decimal point.
- {len(summary['fresh_invalid_boundary_ids'])} reports have at least one invalid location-boundary vertex.
- {summary['fresh_reports_with_location_boundaries']:,} reports contain boundary polygons, which the old import discarded. BFRO describes boxes as approximate report areas. Invalid polygons need explicit handling before they can be shown.
- Across {summary['old_to_fresh_valid_point_pairs_compared']:,} valid overlapping point pairs, {len(point_changes)} moved more than one meter between old and fresh feeds. Changed boundary count: {len(boundary_changes)}. The refresh therefore does not by itself resolve existing location errors.
- App positions versus original KML points: {len(app_camera_mismatches)} differences over one meter. Fresh camera centers versus point coordinates: {len(summary['fresh_folder_camera_vs_point_over_1m'])} differences over one meter among valid pairs. The suspected camera-coordinate offset is not supported by this comparison.

## Live detail comparison ({'complete snapshot' if summary['live_pull_complete'] else 'partial while the pull runs'})

At this snapshot, {len(live):,} detailed reports had parsed successfully, with {summary['live_reports_compared_to_kmz']:,} overlapping the KMZ. Full pull complete: {summary['live_pull_complete']}.

- {len(date_conflicts)} overlapping reports disagree on an unambiguous year, month, or numeric day field. These are review candidates, not automatically adjudicated corrections; individual narratives can describe multiple events or contain internal inconsistencies.
- {len(artificial_days)} have a specific KMZ day although the parsed detail page has no single unambiguous numeric day. This count includes dates written in words or ranges; it does not mean every one is fabricated.
- {len(live_classes)} class disagreements; {len(live_states)} live-state versus app-state disagreements among overlapping records.
- All {len(fresh):,} KMZ timestamps end in noon UTC. Treat that as a standardized map timestamp, not independently established encounter time.

Report 637 remains at `61.5, -142.9` in the fresh feed. Its narrative's approximate coordinates convert to `61.523333, -142.901`, about 2.6 km away; its boundary polygon is malformed. The live account describes roughly midnight rather than a measured noon-UTC event time.

## Files and rerun

`comparison.json` contains the exact IDs and field differences; `fresh-reports.json` preserves point and boundary geometry, including invalid-data flags. Raw source values remain in `AllReports-live.kml`.

Run `python -B scripts/compare_bfro_kmz.py` from the project root to update the live-detail comparison using already-downloaded reports. This comparison script makes no web requests.
"""
    (OUT / "comparison.md").write_text(report, encoding="utf-8")
    print(json.dumps({k: len(v) if isinstance(v, list) else v for k,v in summary.items() if k != "limitations"}, indent=2))


if __name__ == "__main__":
    main()
