"""Lossless consistency screening of every report and all explicit report citations.

Automated screening is distinct from contextual review and encounter verification.
Generic citations are never treated as proof of a duplicate or shared witness.
"""
import hashlib
import difflib
import json
import re
from collections import Counter, defaultdict
from datetime import date, datetime, timezone

from analyze_bfro_coverage import DATA
from bfro_corpus_decisions import DATE_DECISIONS
from bfro_narrative_overlap import screen as screen_narratives
from pull_bfro_full import save


def main():
    source = DATA / 'reports.jsonl'
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    manifest = json.loads((DATA / 'manifest.json').read_text(encoding='utf-8'))
    assert digest == manifest['analysis_sha256']
    with source.open(encoding='utf-8') as stream:
        rows = {r['id']: r for r in map(json.loads, stream)}
    reviews, citations, changes = [], [], []
    texts = defaultdict(list)
    for rid, row in rows.items():
        selected = row['reported_date']
        assert selected['precision'] in {'day', 'month', 'year', 'unresolved', 'multiple_incidents'}
        if selected['value']:
            value = selected['value']
            assert len(value) == {'day': 10, 'month': 7, 'year': 4}[selected['precision']]
            assert date.fromisoformat(value + {4: '-01-01', 7: '-01', 10: ''}[len(value)]) <= date.fromisoformat(manifest['source_snapshot'])
        else:
            assert selected['precision'] in {'unresolved', 'multiple_incidents'}
        assert row['encounter_timestamp'] is None
        flags = []
        if row['status'] != 'current':
            flags.append('unavailable_source_archived')
        if not row['observed']:
            flags.append('observation_missing_in_source')
        if not row['position']:
            flags.append('no_usable_point')
        if not selected['value']:
            flags.append('no_single_analysis_date')
        raw_text = row['observed'] or ''
        normalized = re.sub(r'\W', '', raw_text).casefold()
        if len(normalized) > 100:
            texts[hashlib.sha256(normalized.encode()).hexdigest()].append(rid)
        for field in ('observed', 'follow_up'):
            text = re.split(r'About BFRO Investigator', row[field] or '', flags=re.I)[0]
            for match in re.finditer(r'\breport\s*(?:#|number)?\s*(\d{2,6})\b', text, re.I):
                target = int(match[1])
                if target == rid:
                    continue
                citations.append({'source_id': rid, 'target_id': target, 'field': field,
                                  'excerpt': text[max(0, match.start()-120):match.end()+160],
                                  'target_in_dataset': target in rows,
                                  'disposition': 'retain_as_source_citation_no_automatic_merge'})
        context = row['date_review'].get('corpus_context_decision')
        if rid in DATE_DECISIONS:
            assert context and context['selected_reported_date'] == selected
            changes.append({'id': rid, **context, 'source_url': row['source_url'],
                            'source_sha256': row['provenance']['sha256']})
        reviews.append({'id': rid, 'screening_status': 'complete', 'flags': flags,
                        'date_context_reviewed': selected['basis'] == 'contextual_review',
                        'disposition': 'retain_source_with_explicit_limitations' if flags else 'retain_source_metadata',
                        'source_sha256': row['provenance']['sha256']})
    duplicates = [{'report_ids': ids, 'normalized_observation_sha256': sha,
                   'disposition': 'retain_both_as_repeated_observation_text; do_not_count_as_independent_testimony'}
                  for sha, ids in texts.items() if len(ids) > 1]
    narrative_overlap = screen_narratives(rows)
    save(DATA / 'analysis/narrative-overlap-review.json', {'dataset_sha256': digest, **narrative_overlap})
    assert len(reviews) == len(rows) == manifest['total']
    assert len(changes) == len(DATE_DECISIONS)
    # The Jacksonville investigator explicitly identifies the other witness and
    # discusses incompatible recalled dates. Record the link without picking one.
    assert 'this was the OTHER witness in that report' in rows[20940]['follow_up']
    extra_links = [{'report_ids': [446, 20940], 'relationship': 'source_linked_primary_sighting_date_conflict',
                    'evidence_report': 20940, 'field': 'follow_up',
                    'excerpt': 'this was the OTHER witness in that report',
                    'disposition': 'retain_both; no_shared_date_selected'}]
    repeated_text = [re.sub(r'\W', '', rows[rid]['observed']).casefold() for rid in (1551, 2176)]
    similarity = difflib.SequenceMatcher(None, *repeated_text, autojunk=False).ratio()
    assert similarity > 0.999
    extra_links.append({'report_ids': [1551, 2176], 'relationship': 'source_linked_repeated_narrative',
                        'evidence': 'Both observations reproduce the same two-episode narrative with minor text differences.',
                        'normalized_text_similarity': similarity,
                        'source_hashes': {str(rid): rows[rid]['provenance']['sha256'] for rid in (1551, 2176)},
                        'disposition': 'retain_both_as_overlapping_accounts; no_unique_incident_count'})
    shared = json.loads((DATA / 'analysis/shared-coordinate-review.json').read_text(encoding='utf-8'))
    assert shared['dataset_sha256'] == digest
    links = [l for group in shared['groups'] for l in group['relationships']] + extra_links
    # Connected account groups are for sensitivity analysis, not incident counts.
    parent = {rid: rid for rid, row in rows.items() if row['status'] == 'current'}
    def find(rid):
        while parent[rid] != rid:
            parent[rid] = parent[parent[rid]]
            rid = parent[rid]
        return rid
    groupable = [l['report_ids'] for l in links if l['relationship'].startswith('source_linked_')]
    groupable += [d['report_ids'] for d in duplicates]
    groupable += [d['report_ids'] for d in narrative_overlap['candidate_pairs']
                  if d['disposition'] in {'repeated_primary_account', 'linked_witness_accounts'}]
    for ids in groupable:
        for rid in ids[1:]:
            parent[find(rid)] = find(ids[0])
    groups = defaultdict(list)
    for rid in parent:
        groups[find(rid)].append(rid)
    assert sum(map(len, groups.values())) == len(parent)
    save(DATA / 'analysis/corpus-account-groups.json', {'dataset_sha256': digest,
        'unit': 'account_group_not_unique_incident', 'current_reports': len(parent),
        'account_groups': len(groups), 'groups': list(groups.values()),
        'limitation': 'Only reviewed source links, identical observations and reviewed repeated primary accounts are grouped. Partial passage overlaps are retained separately. No representative date, point, or record is selected.'})
    counts = dict(Counter(flag for r in reviews for flag in r['flags']))
    save(DATA / 'analysis/corpus-review.json', {'generated_at': datetime.now(timezone.utc).isoformat(),
        'dataset_sha256': digest, 'screened_reports': len(reviews), 'screening_complete': True,
        'scope': 'All-record structural, date-validity, availability, exact-text and explicit-citation screening. Context review is separately labeled; this is not a claim every narrative was independently verified.',
        'flag_counts': counts, 'supplemental_date_decisions': changes, 'exact_observation_groups': duplicates,
        'additional_reviewed_links': extra_links, 'source_citations': citations, 'reports': reviews})
    body = f'''# Whole-corpus consistency review

Screened all **{len(reviews):,} records** ({len(parent):,} current, one archived) for structural validity, selected-date validity, missing source observations, usable geometry, repeated observation text, and explicit citations to other reports.

Applied **{len(changes)} additional contextual date decisions** to the derived dataset and browser assets. Uncertain years are withheld; multi-episode reports receive no single report-wide date. Follow-up-supported dates retain only supported precision. Exact evidence and prior values are saved in `corpus-review.json`.

## Account relationships

- Reports 6417 and 6478 have identical observations after punctuation/whitespace normalization. Both originals are retained and grouped for sensitivity analysis.
- The investigator explicitly links 20940 to 446 as another witness, while documenting uncertainty in the recalled date. Neither account is discarded.
- Reports 1551 and 2176 reproduce the same two-episode narrative with minor text differences (normalized-text similarity above 99.9%). Both remain available and share an account group.
- Full-corpus verbatim-overlap screening found seven candidate pairs, all dispositioned in `narrative-overlap-review.json`. Additional repeated accounts 70 / 1603 and 5452 / 5453 share account groups. The partial overlap 1299 / 1506 remains separate because 1506 also contains a distinct firsthand sighting.
- {len(citations)} explicit source citations were inventoried. A citation alone does not establish a shared incident and causes no merge.
- Combined with the shared-coordinate review, the sensitivity export contains **{len(groups):,} account groups** retaining all {len(parent):,} current reports. This is not a unique-incident count.

## Remaining source limitations

All original sources remain intact. Missing observations, unknown coordinates, uncertain dates and conflicting accounts are explicitly retained. No location is inferred from a place-name centroid, and no exact date is invented. Automated screening of all records does not mean all narratives were manually verified. Further review may uncover paraphrased duplicates or contradictions that these checks cannot detect.

Flag counts: `{json.dumps(counts, sort_keys=True)}`.

## Reproduce

```text
python -B scripts/build_bfro_dataset.py
python -B scripts/analyze_bfro_coverage.py
python -B scripts/review_bfro_shared_points.py
python -B scripts/audit_bfro_corpus.py
node scripts/test_bfro_dataset.mjs
```

`corpus-review.json` records a disposition for every ID; `corpus-account-groups.json` preserves every member rather than selecting one report as representative. The manifest and review exports record matching dataset hashes.
'''
    (DATA / 'analysis/CORPUS-REVIEW.md').write_text(body, encoding='utf-8')
    assert hashlib.sha256(source.read_bytes()).hexdigest() == digest
    print(json.dumps({'screened': len(reviews), 'date_decisions': len(changes),
                      'citations': len(citations), 'exact_observation_groups': len(duplicates),
                      'account_groups': len(groups), 'flags': counts}))


if __name__ == '__main__':
    main()
