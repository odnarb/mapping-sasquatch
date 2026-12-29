"""Record reviewed location decisions and proposed overrides; no app writes."""
import json
from collections import Counter
from datetime import datetime, timezone

from pull_bfro_full import ROOT, save


def main():
    root = ROOT / 'data/analysis/bfro-refresh/full-20260914'
    evidence = json.loads((root / 'geometry-state-evidence.json').read_text(encoding='utf-8'))
    queue = json.loads((root / 'review-queue.json').read_text(encoding='utf-8'))
    reviewed_kinds = {'invalid_kmz_point', 'invalid_kmz_boundary', 'state_source_conflict', 'country_province_source_conflict'}
    ledger, overrides = [], []
    for row in evidence['reports']:
        issues = reviewed_kinds.intersection(row['queued_issues'])
        # The evidence pass may discover degenerate polygons before queue regeneration.
        if any(b['error'] for b in row['boundary_validation']):
            issues.add('invalid_kmz_boundary')
        entry = {'id': row['id'], 'reviewed_issues': sorted(issues), 'source_url': row['source_url'],
                 'source_snapshot': row['source_snapshot'], 'decisions': [], 'application_status': 'not_applied'}
        override = {'id': row['id'], 'source_url': row['source_url'], 'application_status': 'not_applied'}
        if issues.intersection({'state_source_conflict', 'country_province_source_conflict'}):
            if not row['matching_county_listing_count'] or row['conflicting_county_listing_states']:
                raise ValueError('Administrative metadata not corroborated: ' + str(row['id']))
            override['administrative_location'] = {
                'country': row['published_country'], 'state': row['published_state'],
                'state_abbrev': row['published_state_code'], 'province': row['published_province'],
                'province_code': row['published_region_code'] if row['published_country'] == 'Canada' else None,
                'provenance': 'published report fields and matching BFRO geographical listing',
                'meaning': 'source attribution, not a coordinate-derived administrative assignment',
            }
            entry['decisions'].append({'action': 'accept_source_administrative_metadata',
                                       'previous_app_state': row['original_app_state'],
                                       'listing_evidence': row['county_listings']})
        if 'invalid_kmz_boundary' in issues:
            override['use_kmz_boundary'] = False
            entry['decisions'].append({'action': 'exclude_malformed_boundary', 'validation': row['boundary_validation'],
                                       'reason': 'Missing/out-of-range vertices or fewer than three distinct vertices cannot define a usable area.'})
        if 'invalid_kmz_point' in issues:
            override['use_kmz_point'] = False
            entry['decisions'].append({'action': 'exclude_invalid_point', 'raw_value': row['raw_kmz_coordinates'],
                                       'reason': 'Do not wrap longitude, insert decimal points, or substitute a nearby-state center.'})
        if 'state_source_conflict' in issues:
            override.update(use_kmz_point=False, use_kmz_boundary=False)
            entry['decisions'].append({'action': 'withhold_disputed_map_geometry',
                                       'diagnostic': row['state_diagnostic_category'],
                                       'reason': 'Retain source metadata; numerical validity or intersection with the state does not establish the encounter location.'})
        candidate = row.get('explicit_source_coordinate')
        if candidate:
            if row['id'] == 65984:
                assert candidate['containing_us_states'] == ['KS']
                assert candidate['source_text'].strip() == 'Location on Map: 39.680008, -95.696218'
                override['replacement_reported_site'] = {'lat': candidate['lat'], 'lng': candidate['lng'],
                    'role': 'source_reported_site', 'accuracy': 'unknown', 'verified_subject_position': False,
                    'source_field': candidate['source_field'], 'source_text': candidate['source_text']}
                entry['decisions'].append({'action': 'accept_explicit_reported_site', 'evidence': candidate})
            else:
                override['context_coordinates'] = [candidate]
                entry['decisions'].append({'action': 'retain_context_coordinate_only', 'evidence': candidate})
        if row['id'] == 39080:
            entry['decisions'].append({'action': 'retain_cross_border_interpretation',
                'observer_region': 'Florida', 'subject_region': 'Georgia (narrative interpretation)',
                'reason': 'The narrative and follow-up put the witnesses on the Florida bank and the subject on the opposite bank. Do not turn the source state label into an assertion about the subject coordinate.'})
        entry['coordinate_repair_complete'] = row['id'] == 65984
        ledger.append(entry)
        overrides.append(override)
    by_id = {r['id']: r for r in ledger}
    remaining_reports, remaining_issues = 0, Counter()
    annotated = []
    for row in queue['reports']:
        row = dict(row)
        row['issues'] = [dict(i) for i in row['issues']]
        for issue in row['issues']:
            done = issue['kind'] in by_id.get(row['id'], {}).get('reviewed_issues', [])
            issue['review_status'] = 'reviewed_decision_recorded' if done else 'pending'
            if not done:
                remaining_issues[issue['kind']] += 1
        if any(i['review_status'] == 'pending' for i in row['issues']):
            remaining_reports += 1
        annotated.append(row)
    stats = {'location_reports_reviewed': len(ledger),
             'reviewed_issue_counts': dict(Counter(kind for r in ledger for kind in r['reviewed_issues'])),
             'accepted_administrative_changes': sum('administrative_location' in o for o in overrides),
             'explicit_reported_site_replacements': sum('replacement_reported_site' in o for o in overrides),
             'remaining_queue_reports': remaining_reports, 'remaining_issue_counts': dict(remaining_issues)}
    save(root / 'location-review-decisions.json', {'reviewed_at': datetime.now(timezone.utc).isoformat(), 'stats': stats, 'reports': ledger})
    save(root / 'location-overrides.proposed.json', {'application_status': 'not_applied',
        'instructions': 'Use published administrative fields. Exclusions refer only to map geometry, never deleting reports. Replacement sites retain unknown accuracy. Observer/context coordinates are not encounter coordinates.',
        'reports': overrides})
    save(root / 'review-queue-progress.json', {'stats': stats, 'reports': annotated})
    report = f"""# Location review: decisions ready

Reviewed {len(ledger)} report records covering all queued geometry and administrative-location issues, plus newly detected province and polygon problems. No app data was changed; these are proposed overrides.

## Accepted metadata decisions

- **77 US state assignments:** use the published state as attributed report metadata. All 77 agree with BFRO's geographic listings. This does not validate the disputed KMZ points.
- **183 Canadian reports:** restore the published country/province and remove the inferred US state. All 183 agree with the provincial listing. The original state comparison missed these because they use PROVINCE and COUNTRY fields instead of STATE.

## Geometry decisions

- Exclude all **10 invalid point coordinates** from plotting. Preserve their raw values and report text.
- Exclude **184 unusable boundary polygons**: 135 with invalid vertices, plus 49 with fewer than three distinct vertices found by the broader validation pass.
- Withhold the disputed KMZ geometry for the 77 US-state conflicts until it is independently resolved or replaced by supported source coordinates. A valid polygon crossing a state boundary is not sufficient confirmation: several are extremely long, narrow rectangles.
- **Report 65984:** accept the explicit published map location `39.680008, -95.696218` in Kansas as a source-reported site with unknown accuracy. It is about 73.7 km from the KMZ point. The old point and boundary should be excluded.
- **Report 69304:** retain `40.080513, -81.514646` as the boat/observer position only. The sound came from south of that position. Its source location remains unresolved.
- **Report 39080:** preserve the Florida–Georgia border context. The witnesses were on the Florida bank and the subject on the opposite bank. The published DMS coordinate is contextual and should not become a precise subject location.

Among the 77 US-state conflicts, 9 have invalid points, 3 have valid coordinates outside all US state polygons, 39 fall in another state without a matching boundary intersection, 4 are within 1 km of a state border, and 22 have an approximate boundary intersecting the published state. These are diagnostics based on the existing local state polygons, not independent geolocation verification.

## Queue status

The expanded source queue contains {len(queue['reports'])} unique reports. Location decisions have been recorded for {len(ledger)} of them; issues overlap.

There are **{remaining_reports} records with pending non-location issues**: 698 date conflicts, 47 source-field gaps, and one unavailable report. Counts overlap. A location issue marked reviewed means a handling decision exists, not that coordinates have been repaired or that an app change has been applied.

## Artifacts

- `location-review-decisions.json`: per-report decisions with supporting source snapshots and listings.
- `location-overrides.proposed.json`: concrete administrative changes, geometry exclusions, and the one accepted source-coordinate replacement.
- `geometry-state-evidence.json`: point/state diagnostics, polygon validation, and narrative-coordinate context.
- `boundary-validation.json`: validation of boundary rings across all 4,483 fresh KMZ reports.
- `review-queue-progress.json`: the original issue queue annotated with review status.

All work used saved sources; no new website requests were made. The next batch is the date conflicts.
"""
    (root / 'LOCATION-REVIEW.md').write_text(report, encoding='utf-8')
    print(json.dumps(stats, indent=2))


if __name__ == '__main__':
    main()
