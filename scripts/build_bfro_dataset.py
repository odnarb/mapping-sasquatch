"""Build versioned analysis JSONL and browser assets from reviewed local sources.

Run after the review scripts. Original map data, cached sources and review ledgers
are immutable inputs. No network requests; no coordinate/date fallback to legacy.
"""
import hashlib
import json
import math
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from pull_bfro_full import ROOT, save
from review_bfro_dates import normalize, effective_date
from bfro_corpus_decisions import apply_date_decision
from bfro_snapshot import BASE, UPDATE, DATA, ADDED, REVISED, check_updates, clean_fields, review_date

RUN = BASE
PUBLIC = UPDATE / 'browser'
PROVINCES = {'Alberta': 'AB', 'British Columbia': 'BC', 'Manitoba': 'MB',
    'New Brunswick': 'NB', 'Newfoundland and Labrador': 'NL', 'Northwest Territories': 'NT',
    'Nova Scotia': 'NS', 'Nunavut': 'NU', 'Ontario': 'ON', 'Prince Edward Island': 'PE',
    'Quebec': 'QC', 'Saskatchewan': 'SK', 'Yukon': 'YT'}
SUPPLEMENTAL_LOCATION_REVIEW = {
    10734: ('MN', 'nearest_town', 'Fort Frances'),
    15419: ('OR', 'nearest_town', 'Between Osoyoos & Greenwood, BC'),
    16853: ('NY', 'location_details', 'Near Highway 29, north of Brockville, on the way to Graham lake.'),
}


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def save_public_report(path, value):
    # Most reports are unchanged between review batches. Avoid replacing their
    # browser assets repeatedly (Windows scanners can delay atomic replacements).
    serialized = json.dumps(value, indent=2, ensure_ascii=False)
    if path.exists() and path.read_text(encoding='utf-8') == serialized:
        return
    save(path, value)


def valid_point(p):
    return isinstance(p, dict) and all(isinstance(p.get(k), (int, float)) and
        math.isfinite(p[k]) and abs(p[k]) <= limit for k, limit in [('lat', 90), ('lng', 180)])


def main():
    summary = check_updates()
    geometry = read(UPDATE / 'geometry-review.json')
    assert not geometry['totals']['pending'] and not geometry['changed_existing_geometry']
    decisions = {r['id']: r for r in geometry['reports']}
    assert set(decisions) == ADDED
    progress = read(RUN / 'review-queue-progress.json')
    assert progress['stats']['review_disposition_status'] == 'complete'
    original_hash = hashlib.sha256((ROOT / 'data/BFRO-reports-states-map.json').read_bytes()).hexdigest()
    states = {s['name']: s['stusab'] for s in read(ROOT / 'data/us-state-boundaries.json')}
    locations = {r['id']: r for r in read(RUN / 'location-overrides.proposed.json')['reports']}
    locations.update(decisions)
    dates = {r['id']: r['reported_date'] for r in read(RUN / 'date-overrides.proposed.json')['reports']}
    fresh = {r['bfroReportId']: r for r in read(UPDATE / 'fresh-reports.json')}
    invalid_boundaries = {r['id'] for r in read(RUN / 'boundary-validation.json')['invalid_boundaries']}
    output = DATA
    output.mkdir(exist_ok=True)
    (PUBLIC / 'reports').mkdir(parents=True, exist_ok=True)
    rows, compact, region_names, supplemental = [], [], {}, []
    base_ids = set(read(RUN / 'checkpoint.json')['reports_done'])
    assert len(base_ids) == 5541 and not base_ids.intersection(ADDED) and REVISED <= base_ids
    for rid in sorted(base_ids | ADDED):
        origin = UPDATE if rid in ADDED or rid in REVISED else RUN
        path = origin / 'reports' / f'{rid}.json'
        source = read(path)
        assert rid == source['bfroReportId']
        if rid in REVISED:
            source['existing'] = read(RUN / 'reports' / path.name).get('existing', [])
        provenance = source['provenance']
        assert hashlib.sha256((origin / 'cache' / provenance['snapshot']).read_bytes()).hexdigest() == provenance['sha256'], rid
        p = source.get('proposed') or {}
        fields = p.get('source_fields', {})
        if rid in ADDED:
            assert source['status'] == 'parsed' and not p['source_missing_fields']
            fields = clean_fields(rid, fields)
        archived = source['status'] == 'unavailable'
        location = dict(locations.get(rid, {}))
        k = fresh.get(rid, {})
        if rid in SUPPLEMENTAL_LOCATION_REVIEW:
            us_state, evidence_field, quote = SUPPLEMENTAL_LOCATION_REVIEW[rid]
            assert fields.get('country') == 'Canada' and fields.get(evidence_field) == quote
            extra = {'id': rid, 'action': 'withhold_disputed_kmz_geometry', 'us_polygon_containing_point': us_state,
                'raw_position': k.get('position'), 'evidence_field': evidence_field, 'evidence_quote': quote,
                'source_url': source['url'], 'provenance': provenance,
                'reason': 'Published Canadian location conflicts with a KMZ point inside a US state polygon. No replacement coordinates inferred.'}
            supplemental.append(extra)
            location.update(use_kmz_point=False, use_kmz_boundary=False, supplemental_review=extra)
        state, province = fields.get('state'), fields.get('province')
        admin = location.get('administrative_location') or {
            'country': 'United States' if state in states else fields.get('country'),
            'state': state if state in states else None, 'state_abbrev': states.get(state),
            'province': province, 'province_code': PROVINCES.get(province)}
        if archived:
            region, region_label = 'ARCHIVE', 'Archived · unavailable source'
        elif admin.get('state_abbrev'):
            region, region_label = admin['state_abbrev'], admin['state']
        elif admin.get('province_code'):
            region, region_label = 'CA-' + admin['province_code'], admin['province'] + ', Canada'
        else:
            region, region_label = 'OTHER', fields.get('country') or 'International / unspecified'
        region_names[region] = region_label
        position = k.get('position') if valid_point(k.get('position')) and location.get('use_kmz_point', True) else None
        role = 'approximate_kmz_point' if position else None
        replacement = location.get('replacement_reported_site')
        if replacement:
            assert valid_point(replacement)
            position = {key: replacement[key] for key in ('lat', 'lng')}
            role = 'source_reported_site'
        boundaries = k.get('boundary_rings', []) if rid not in invalid_boundaries and location.get('use_kmz_boundary', True) else []
        if archived:
            position, boundaries, role = None, [], None
        if rid in dates:
            date_review = dates[rid]
        else:
            try:
                date_review = normalize(fields)
            except (ValueError, OverflowError):
                date_review = {'raw': {key: fields.get(key) for key in ('year', 'season', 'month', 'date')},
                    'normalized_published_value': None, 'precision': 'unresolved', 'flags': ['unparseable_calendar_date']}
            date_review['selected_reported_date'] = effective_date(date_review)
        date_review = apply_date_decision(rid, fields, p.get('follow_up'), date_review)
        if origin == UPDATE:
            date_review = review_date(rid, fields, p.get('follow_up'), date_review, k)
        selected_date = date_review['selected_reported_date']
        old = (source.get('existing') or [{}])[0]
        title = p.get('title') or old.get('name') or f'BFRO Report {rid}'
        map_status = 'source_reported_site' if replacement else 'approximate_location' if position else 'area_only' if boundaries else 'no_usable_location'
        row = {'id': rid, 'title': title, 'source_url': source['url'], 'status': 'archived' if archived else 'current',
            'classification': p.get('sightingClass') or old.get('sightingClass'),
            'region': region, 'region_label': region_label, 'administrative_location': admin,
            'county': fields.get('county'), 'nearest_town': fields.get('nearest_town'),
            'reported_date': selected_date, 'raw_date_fields': date_review['raw'],
            'date_review': date_review, 'encounter_timestamp': None,
            'position': position, 'position_role': role, 'boundary_rings': boundaries,
            'map_status': map_status, 'location_accuracy': 'unknown',
            'context_coordinates': location.get('context_coordinates', []),
            'source_fields': fields, 'observed': fields.get('observed') or None,
            'follow_up': p.get('follow_up') or None, 'source_missing_fields': p.get('source_missing_fields', []),
            'provenance': provenance, 'original_kmz': k or None,
            'location_review': location or None, 'legacy_records': source.get('existing', []),
            'review_scope': 'Reviewed source-conflict handling; not independent verification of encounters.'}
        if rid in ADDED:
            assert region == location['region_code']
            row['map_note'] = location.get('point_represents') or location['reason']
        rows.append(row)
        index_row = {key: row[key] for key in ('id', 'title', 'source_url', 'status', 'classification', 'region',
            'county', 'nearest_town', 'reported_date', 'raw_date_fields', 'position', 'map_status')}
        compact.append(index_row)
        save_public_report(PUBLIC / 'reports' / f'{rid}.json', {key: val for key, val in row.items()
            if key not in ('original_kmz', 'legacy_records', 'location_review', 'date_review')})
    assert {r['id'] for r in rows} == base_ids | ADDED and len(rows) == len(base_ids) + len(ADDED)
    # Every baseline decision remains in force, including on the two edited pages.
    active = {r['id']: r for r in rows}
    with (RUN / 'reviewed-dataset/reports.jsonl').open(encoding='utf-8') as stream:
        for prior in map(json.loads, stream):
            current = active[prior['id']]
            for key in ('position', 'boundary_rings', 'reported_date', 'region', 'status', 'classification'):
                assert prior[key] == current[key], (prior['id'], key)
            if prior['id'] not in REVISED:
                assert prior['provenance'] == current['provenance'] and prior['source_fields'] == current['source_fields']
    with (output / 'reports.jsonl').open('w', encoding='utf-8', newline='\n') as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + '\n')
    counts = Counter(r['region'] for r in rows)
    metadata = {'built_at': datetime.now(timezone.utc).isoformat(), 'source_snapshot': summary['completed_at'][:10],
        'baseline_snapshot': '2026-09-14', 'update_run': UPDATE.name,
        'added_ids': sorted(ADDED), 'revised_ids': sorted(REVISED), 'refetched_reports': len(summary['parsed']),
        'total': len(rows), 'current': sum(r['status'] == 'current' for r in rows),
        'with_points': sum(r['position'] is not None for r in rows),
        'with_boundaries': sum(bool(r['boundary_rings']) for r in rows),
        'map_status_counts': dict(Counter(r['map_status'] for r in rows)),
        'regions': [{'code': code, 'label': region_names[code], 'count': count} for code, count in sorted(counts.items(), key=lambda x: region_names[x[0]])],
        'original_map_sha256': original_hash,
        'analysis_sha256': hashlib.sha256((output / 'reports.jsonl').read_bytes()).hexdigest(),
        'inputs_sha256': {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest() for path in
            [RUN / 'location-overrides.proposed.json', RUN / 'date-overrides.proposed.json', UPDATE / 'fresh-reports.json',
             UPDATE / 'geometry-review.json', UPDATE / 'summary.json', ROOT / 'scripts/bfro_snapshot.py',
             ROOT / 'scripts/bfro_corpus_decisions.py']}}
    save(PUBLIC / 'index.json', {'metadata': metadata, 'reports': compact})
    save(output / 'manifest.json', metadata)
    save(output / 'supplemental-location-review.json', {'reports': supplemental})
    assert hashlib.sha256((ROOT / 'data/BFRO-reports-states-map.json').read_bytes()).hexdigest() == original_hash
    (output / 'README.md').write_text('''# Reviewed BFRO dataset

Regenerate from the repository root with `npm run data:build`. This combines the September 14, 2026 crawl with the December 12 incremental refresh. See the parent directory for the 44 pages fetched, 30 additions, two revisions, KMZ and location review. This was not a repeat crawl of all historical reports.

`reports.jsonl` contains all fetched IDs, including unavailable report 26767. Read one physical line at a time; source text can contain Unicode line separators. `manifest.json` records counts and input/output hashes. Browser assets are generated under `public/bfro-reviewed/`.

Use `reported_date` for date grouping, respecting its precision and null value. Never fall back to the original KMZ timestamp. Dates are reported metadata, not independently verified events. Multiple-incident records do not have a single report-wide date. Raw date text remains available.

Only `position` and `boundary_rings` are approved for current map display. Points and boundaries describe approximate source locations with unknown accuracy. Do not substitute `context_coordinates` (which may locate an observer), legacy geometry or excluded KMZ geometry. Missing geometry is retained as a searchable text record, not assigned a region center.

Administrative labels reflect published source attribution. Archived records are explicitly separate. Original KMZ values, legacy records, source fields, investigator follow-ups and snapshot hashes remain in the analysis export for reproducibility. Original data and review ledgers are unchanged; this is a derived dataset.
''', encoding='utf-8')
    print(json.dumps({k: metadata[k] for k in ('total', 'current', 'with_points', 'with_boundaries', 'map_status_counts')}, indent=2))


if __name__ == '__main__':
    main()
