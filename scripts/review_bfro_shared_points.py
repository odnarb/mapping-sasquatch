"""Audit exact coordinate collisions using cached source evidence; retain every report."""
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone

from analyze_bfro_coverage import DATA, table
from pull_bfro_full import save

# These are relationships asserted by the published accounts, not verified events.
LINKS = [
    ([31648, 33256], 'source_linked_event_series', 33256, 'follow_up',
     'we can confirm that both men were present for and witnesses to the same events.',
     'Overlapping multi-day training accounts; do not interpret the pair as one precisely dated encounter.'),
    ([26823, 28200], 'source_linked_primary_sighting', 28200, 'follow_up',
     'The son decided to file his own report, so these two reports will be linked.',
     'Father and son describe the same primary sighting; the father also reports later activity.'),
    ([13918, 14144], 'source_linked_primary_sighting', 13918, 'follow_up',
     "Note the passenger's report, Report #14144.", 'Driver and passenger accounts of the same road crossing.'),
    ([1796, 28709], 'source_linked_primary_sighting', 28709, 'follow_up',
     'After comparing notes they realized that they saw the same three Bigfoots only a few minutes apart.',
     'Source links the observations, but the recalled years disagree; retain both date claims.'),
    ([1776, 1777], 'source_linked_overlapping_account', 1777, 'follow_up',
     'This encounter and the following BFRO report Report#1776 are mates.',
     'Substantially repeated narrative, expanded in 1777 with family observations and other activity.'),
    ([36830, 39360], 'source_linked_primary_sighting_date_conflict', 36830, 'follow_up',
     'See report Report #39360 for more detailed information.',
     '36830 describes the other driver confirming the same sighting and links 39360. Selected dates differ by seven days (June 28 versus June 21, 2012); no date winner selected.'),
    ([1955, 2887], 'possible_overlap_unresolved', 1955, 'observed',
     'approximately two minutes of extremely loud screaming was heard.',
     'Similar late-night cabin screams and overlapping recollections, but no explicit source link. Season and location descriptions differ; retain separately.'),
    ([2309, 2310], 'linked_follow_on_investigation', 2310, 'observed',
     'Tracks were first spotted yesterday by reserve Deputy Elbert Miller',
     'Successive newspaper coverage of the search and tracks after the Cold Springs alarm. Follow-on evidence, not two interchangeable eyewitness sightings; source also discusses shoe prints and a possible mountain lion.'),
    ([1680, 1681, 1682], 'related_distinct_episodes', 1680, 'observed',
     'I will break these down into the three events', 'Same narrative series explicitly distinguishes three events.'),
    ([5697, 5770], 'related_distinct_episodes', 5770, 'observed',
     'roughly ten days after our encounter at the dry wash.', 'Same witness describes a later episode at home.'),
    ([57880, 59073], 'related_distinct_episodes', 59073, 'follow_up',
     "The witness's first sighting, two weeks earlier", 'Same witness, two reported sightings two weeks apart.'),
    ([36306, 39267], 'related_distinct_episodes', 39267, 'follow_up',
     "This is the witness' second sighting near this same railroad crossing.", 'Same witness, separately described sightings.'),
    ([32196, 39852], 'related_series_possible_overlap', 39852, 'follow_up',
     'The submitter had previously submitted his own report', 'Family encounter series and a specific account from the same submitter; independence cannot be assumed.'),
    ([3794, 3822], 'related_series_possible_overlap', 3822, 'follow_up',
     'The sister of the witness submitted report 3794.', 'Sibling reports, recurring annual visits and calls; 3822 also mentions 2001 tracks. Different headline dates do not establish independent episodes.'),
    ([30238, 30504], 'related_distinct_episodes', 30238, 'follow_up',
     'Since this sighting, another witness submitted a report from the same location', 'Same gas well location, separately described encounters.'),
    ([27459, 27480], 'related_distinct_episodes', 27480, 'follow_up',
     "This brother's wife had a recent sighting of a similar creature", 'Related family accounts separated by about twenty years.'),
    ([36246, 40474], 'related_distinct_episodes', 40474, 'follow_up',
     'The witness had previously submitted another report', 'Same witness, separately described August and October episodes.'),
    ([28525, 30601], 'related_distinct_episodes', 30601, 'observed',
     'We saw the pyramid and the arched tree that was posted in Report # 28525.', 'Later visit revisits previously published structures; repeated structure evidence is not independent.'),
    ([28703, 28899], 'related_distinct_episodes', 28899, 'follow_up',
     'There was a sighting near this same bridge later in the same year', 'Source explicitly distinguishes sightings in the same year.'),
    ([27692, 28429], 'related_distinct_episodes', 28429, 'observed',
     'After my friend found footprints there this spring I decided it report it.', 'Older sighting reported after a friend found footprints; separate episode, related reporting context.'),
]


def main():
    source = DATA / 'reports.jsonl'
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    coverage = json.loads((DATA / 'analysis/coverage.json').read_text(encoding='utf-8'))
    assert digest == coverage['dataset_sha256']
    with source.open(encoding='utf-8') as stream:
        rows = {int(r['id']): r for r in map(json.loads, stream)}
    groups = coverage['shared_point_groups']
    decisions = []
    linked = []
    for ids, kind, evidence_id, field, excerpt, note in LINKS:
        assert excerpt in (rows[evidence_id][field] or ''), (evidence_id, excerpt)
        link = {'report_ids': ids, 'relationship': kind, 'note': note,
                'evidence': {'report_id': evidence_id, 'field': field, 'excerpt': excerpt,
                             'source_url': rows[evidence_id]['source_url'],
                             'source_sha256': rows[evidence_id]['provenance']['sha256']}}
        linked.append(link)
    for group in groups:
        ids = set(map(int, group['report_ids']))
        relationships = [link for link in linked if set(link['report_ids']) <= ids]
        members = []
        for report_id in sorted(ids):
            row = rows[report_id]
            members.append({'id': report_id, 'title': row['title'],
                            'reported_date': row['reported_date'],
                            'source_url': row['source_url'],
                            'source_sha256': row['provenance']['sha256'],
                            'observation_present': bool(row['observed'])})
        decisions.append({**group, 'screening_status': 'complete', 'members': members,
                          'relationships': relationships,
                          'disposition': 'retain_all_reports',
                          'assessment': 'Source relationship recorded; preserve episode and date distinctions.' if relationships else
                          'Different published dates or encounter contexts. Exact coordinate equality does not establish a duplicate or independent incidents; no same-event relationship assigned.'})
    assert len(decisions) == 38
    assert sum(len(g['members']) for g in decisions) == 81
    assert all(sum(set(link['report_ids']) <= set(map(int, g['report_ids'])) for g in groups) == 1 for link in linked)
    # A sensitivity grouping only. It is deliberately not an incident count or a
    # representative-record subset: every source remains available in each unit.
    collapse_types = {'source_linked_event_series', 'source_linked_primary_sighting',
                      'source_linked_overlapping_account', 'source_linked_primary_sighting_date_conflict'}
    linked_units = [link['report_ids'] for link in linked if link['relationship'] in collapse_types]
    covered = {i for unit in linked_units for i in unit}
    units = [{'report_ids': unit, 'kind': 'source_linked_account_group'} for unit in linked_units]
    units += [{'report_ids': [i], 'kind': 'ungrouped_report'} for i, row in rows.items()
              if row['status'] == 'current' and i not in covered]
    flattened = [i for unit in units for i in unit['report_ids']]
    current_ids = {i for i, row in rows.items() if row['status'] == 'current'}
    assert set(flattened) == current_ids and len(flattened) == len(set(flattened))
    output = {'generated_at': datetime.now(timezone.utc).isoformat(), 'dataset_sha256': digest,
              'scope': 'Exact coordinate collisions only; published narrative relationship screening, not independent verification or a whole-corpus duplicate audit.',
              'groups_reviewed': len(decisions), 'reports_reviewed': 81,
              'relationship_counts': dict(Counter(link['relationship'] for link in linked)),
              'groups': decisions}
    save(DATA / 'analysis/shared-coordinate-review.json', output)
    save(DATA / 'analysis/account-group-sensitivity.json', {
        'dataset_sha256': digest, 'unit': 'account group, NOT unique incident',
        'limitation': 'Only six explicitly linked pairs among exact coordinate collisions are grouped. Sources can describe multiple events, disagree on dates, and link to records elsewhere. No representative date or location chosen.',
        'current_reports': len(current_ids), 'account_groups': len(units), 'groups': units})
    md = ['# Shared-coordinate review', '',
          'Screened all **38 exact-coordinate groups (81 reports)** against published titles, dates, and cached source context. Explicit and ambiguous relationships received narrative review. All reports, dates, and coordinates remain unchanged.', '',
          '## Findings', '',
          '- Six source-linked pairs describe overlapping sightings or event series. These are relationships asserted in the reports, not independently verified events.',
          '- The Ohio pair 36830 / 39360 is explicitly linked but retains conflicting June 28 / June 21, 2012 dates. Idaho 1796 / 28709 also has incompatible year recollections.',
          '- Pinecrest 1955 / 2887 remains a possible overlap without an explicit source link.',
          '- Cold Springs 2309 / 2310 is successive investigation coverage. Other links describe recurring visits, family reports, or distinct episodes from the same witness.',
          f'- Grouping six source-linked pairs preserves **{len(current_ids):,} reports in {len(units):,} account groups**. Neither number is a unique-incident estimate.', '',
          '## Recorded relationships', '',
          table(['Reports', 'Relationship', 'Assessment'],
                [(' / '.join(str(i) for i in l['report_ids']), l['relationship'], l['note']) for l in linked]), '',
          '## All coordinate groups', '',
          table(['Reports', 'Recorded relationships', 'Disposition'],
                [(' / '.join(str(i) for i in g['report_ids']), '; '.join(l['relationship'] for l in g['relationships']) or 'No same-event relationship assigned', 'Retain all') for g in decisions]), '',
          '## Reproduce and interpret', '',
          '`python -B scripts/review_bfro_shared_points.py` validates source excerpts, dataset hashes, collision membership, and lossless account-group coverage. Evidence excerpts, source URLs and source hashes are in `shared-coordinate-review.json`.', '',
          'This is an exact-coordinate screen, not a whole-corpus duplicate review. Related reports may have different or missing coordinates. Distinct dates do not prove independence. Repeated point placement has unknown positional accuracy and cannot establish a precise hotspot. No dates were reconciled during this review.', '']
    (DATA / 'analysis/SHARED-COORDINATE-REVIEW.md').write_text('\n'.join(md), encoding='utf-8')
    assert hashlib.sha256(source.read_bytes()).hexdigest() == digest
    print(json.dumps({'groups_reviewed': 38, 'reports_retained': 81,
                      'source_linked_pairs': len(linked_units), 'sensitivity_account_groups': len(units),
                      'input_unchanged': True}))


if __name__ == '__main__':
    main()
