"""Reproducible descriptive analysis of reviewed BFRO records; no network/writes to inputs."""
import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone

from pull_bfro_full import save
from bfro_snapshot import DATA


def percent(part, whole):
    return round(100 * part / whole, 2) if whole else None


def coverage(rows):
    return {'reports': len(rows), 'with_point': sum(r['position'] is not None for r in rows),
        'point_coverage_percent': percent(sum(r['position'] is not None for r in rows), len(rows)),
        'with_boundary': sum(bool(r['boundary_rings']) for r in rows),
        'with_year': sum(r['reported_date']['precision'] in ('year', 'month', 'day') for r in rows),
        'with_day': sum(r['reported_date']['precision'] == 'day' for r in rows),
        'with_observation': sum(bool(r['observed']) for r in rows),
        'with_follow_up': sum(bool(r['follow_up']) for r in rows)}


def table(headers, rows):
    return '\n'.join(['| ' + ' | '.join(headers) + ' |', '| ' + ' | '.join('---' for _ in headers) + ' |'] +
                     ['| ' + ' | '.join(str(v) for v in row) + ' |' for row in rows])


def main():
    source = DATA / 'reports.jsonl'
    source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    manifest = json.loads((DATA / 'manifest.json').read_text(encoding='utf-8'))
    assert source_hash == manifest['analysis_sha256']
    with source.open(encoding='utf-8') as stream:
        rows = [json.loads(line) for line in stream]
    ids = [r['id'] for r in rows]
    assert len(ids) == len(set(ids)) == manifest['total']
    current = [r for r in rows if r['status'] == 'current']
    archived = [r for r in rows if r['status'] != 'current']
    groups = {key: defaultdict(list) for key in ('class', 'region', 'country', 'decade')}
    years = defaultdict(list)
    coordinates = defaultdict(list)
    for row in current:
        groups['class'][row['classification'] or 'Unspecified'].append(row)
        groups['region'][row['region_label']].append(row)
        groups['country'][row['administrative_location'].get('country') or 'International / unspecified'].append(row)
        date = row['reported_date']
        if date['precision'] in ('year', 'month', 'day'):
            assert date['value'] and len(date['value']) >= 4
            year = int(date['value'][:4])
            years[str(year)].append(row)
            groups['decade'][str(year // 10 * 10) + 's'].append(row)
        if row['position'] is not None:
            p = row['position']
            coordinates[(p['lat'], p['lng'])].append(row['id'])
    metrics = coverage(current)
    by_group = {name: {label: coverage(records) for label, records in sorted(group.items())}
                for name, group in groups.items()}
    collisions = [{'latitude': lat, 'longitude': lng, 'report_ids': reports, 'count': len(reports)}
                  for (lat, lng), reports in coordinates.items() if len(reports) > 1]
    collisions.sort(key=lambda c: (-c['count'], c['latitude'], c['longitude']))
    cohorts = {
        'all_current': [r['id'] for r in current],
        'archived': [r['id'] for r in archived],
        'with_point': [r['id'] for r in current if r['position'] is not None],
        'without_point': [r['id'] for r in current if r['position'] is None],
        'with_year': [r['id'] for r in current if r['reported_date']['precision'] in ('year', 'month', 'day')],
        'with_month': [r['id'] for r in current if r['reported_date']['precision'] in ('month', 'day')],
        'with_day': [r['id'] for r in current if r['reported_date']['precision'] == 'day'],
        'with_point_and_year': [r['id'] for r in current if r['position'] is not None and r['reported_date']['precision'] in ('year', 'month', 'day')],
        'no_single_date': [r['id'] for r in current if r['reported_date']['value'] is None],
    }
    assert set(cohorts['with_point']).isdisjoint(cohorts['without_point'])
    assert set(cohorts['with_point']) | set(cohorts['without_point']) == set(cohorts['all_current'])
    assert set(cohorts['with_year']).isdisjoint(cohorts['no_single_date'])
    assert set(cohorts['with_year']) | set(cohorts['no_single_date']) == set(cohorts['all_current'])
    assert set(cohorts['with_day']) <= set(cohorts['with_month']) <= set(cohorts['with_year'])
    precision = Counter(r['reported_date']['precision'] for r in current)
    basis = Counter(r['reported_date']['basis'] for r in current)
    result = {'generated_at': datetime.now(timezone.utc).isoformat(), 'dataset_sha256': source_hash,
        'unit': 'unique BFRO report ID, not individual encounter or independently verified event',
        'total_records': len(rows), 'archived_records': len(archived), 'current': metrics,
        'date_precision': dict(precision), 'date_basis': dict(basis), 'groups': by_group,
        'year_counts': {year: coverage(records) for year, records in sorted(years.items())},
        'cohort_sizes': {key: len(value) for key, value in cohorts.items()},
        'shared_point_groups': collisions,
        'shared_point_reports': sum(c['count'] for c in collisions),
        'retrieval_range_utc': {'first': min(r['provenance']['retrieved_at'] for r in rows),
                                'last': max(r['provenance']['retrieved_at'] for r in rows)}}
    output = DATA / 'analysis'
    output.mkdir(exist_ok=True)
    save(output / 'coverage.json', result)
    save(output / 'cohorts.json', {'dataset_sha256': source_hash, 'report_ids': cohorts,
        'limits': 'Eligibility reflects available reported fields only. Locations have unknown accuracy; dates are not independently verified. Do not treat report counts as encounter counts.'})
    region_table = table(['Region', 'Reports', 'With point', 'Point coverage'],
        [(label, c['reports'], c['with_point'], f"{c['point_coverage_percent']:.1f}%")
         for label, c in sorted(by_group['region'].items(), key=lambda pair: -pair[1]['reports'])])
    class_table = table(['Source class', 'Reports', 'With point', 'Point coverage'],
        [(label, c['reports'], c['with_point'], f"{c['point_coverage_percent']:.1f}%") for label, c in by_group['class'].items()])
    dates_table = table(['Reported date precision', 'Reports', 'Share of current reports'],
        [(label, count, f'{percent(count, len(current)):.1f}%') for label, count in precision.items()])
    countries_table = table(['Published country', 'Reports', 'With point', 'Point coverage'],
        [(label, c['reports'], c['with_point'], f"{c['point_coverage_percent']:.1f}%") for label, c in by_group['country'].items()])
    decade_table = table(['Reported decade', 'Reports with a usable year', 'With point'],
        [(label, c['reports'], c['with_point']) for label, c in by_group['decade'].items()])
    report = f'''# BFRO coverage and analysis readiness

## Scope

This analysis covers **{len(current):,} current reports**, with **{len(archived)} archived unavailable report** kept separately. The unit is a unique report ID. A report may contain multiple incidents or repeat an account; these are not counts of unique encounters or verified events.

Inputs are the reviewed snapshot collected across {result['retrieval_range_utc']['first'][:10]} to {result['retrieval_range_utc']['last'][:10]} UTC. No new source requests were made. Dataset SHA-256: `{source_hash}`.

## Main findings

- **{metrics['with_point']:,} current reports ({metrics['point_coverage_percent']:.1f}%) have usable map points.** The other {len(cohorts['without_point']):,} remain in the analysis. Missing geometry can reflect absent KMZ coverage or rejected geometry; it does not mean a report lacks a location description.
- **{metrics['with_day']:,} ({percent(metrics['with_day'], len(current)):.1f}%) have day-level reported dates.** There are {len(cohorts['with_year']):,} usable for reported-year grouping and {len(cohorts['no_single_date']):,} without a single selected date. Day-level precision is not a claim of historical certainty.
- **{len(cohorts['with_point_and_year']):,} reports have both a map point and a usable year.** Analyses requiring both fields use this smaller cohort, not the full collection.
- **{len(collisions)} exact coordinate groups are shared by {result['shared_point_reports']} report IDs.** These may be repeated approximate source locations; they are not evidence of duplicate reports or genuine local clusters. Do not automatically deduplicate or count them as precise hotspots.
- **{len(current)-metrics['with_observation']} lack observation text; {metrics['with_follow_up']:,} include a follow-up.** Missing text is preserved rather than fabricated.

## Geography coverage and selection effects

{countries_table}

{class_table}

These percentages show that a map-only sample is not equally complete across countries and source classes. Retain the denominator for each comparison. No statistical adjustment is attempted: the reasons for missing coordinates and reporting effort are not measured.

## Date precision

{dates_table}

{basis.get('contextual_review', 0):,} reports have explicit contextual date-review dispositions; the other {basis.get('published_fields_only', 0):,} use published-field normalization. The earlier review addressed detected source conflicts, not every narrative in the entire collection. A cleanly parsed day is not necessarily a witness-confirmed day. Use `reported_date` and its precision; never backfill from KMZ noon UTC values.

## Regional report counts

Sorted by current report count. Administrative regions are source attribution, not a coordinate-derived assignment. Counts are affected by reporting, source selection and publication; they are not prevalence or encounter-rate estimates. Population, area, access and observer effort have not been controlled.

{region_table}

## Reported decades

{decade_table}

These summarize attributed encounter years, not publication years. Reports with unresolved dates and multiple incidents are excluded from this table and counted above. Recent years, especially the collection year, are incomplete; retrospectively submitted reports and unknown reporting effort prevent interpreting this as a trend in underlying activity.

## Appropriate next analyses

1. Broad region/decade summaries using the supplied eligible cohorts, always showing excluded counts and source-date precision.
2. Compare findings with and without field-only day values and repeated coordinates to test sensitivity to source limitations.
3. Develop a reviewed observation-coding guide before classifying behavior from narratives. Keyword mentions can refer to comparisons, negation, investigator biographies or earlier incidents.

Avoid fine-distance clustering, exact travel paths, time-of-day patterns inferred from KMZ, and claims that report frequency measures underlying occurrence. All selected locations have unknown accuracy. The source-reported replacement site also has unknown accuracy.

## Reproduce

Run `python -B scripts/analyze_bfro_coverage.py` from the repository root. `coverage.json` contains all aggregate counts and coordinate-sharing groups; `cohorts.json` contains exact report IDs for each eligible subset. Both identify the source dataset by hash. No source or app files are modified.
'''
    (output / 'COVERAGE-ANALYSIS.md').write_text(report, encoding='utf-8')
    assert hashlib.sha256(source.read_bytes()).hexdigest() == source_hash
    assert sum(precision.values()) == len(current)
    assert all(sum(c['reports'] for c in by_group[name].values()) == len(current) for name in ('class', 'region', 'country'))
    print(json.dumps({key: result[key] for key in ('current', 'date_precision', 'cohort_sizes', 'shared_point_reports')}, indent=2))


if __name__ == '__main__':
    main()
