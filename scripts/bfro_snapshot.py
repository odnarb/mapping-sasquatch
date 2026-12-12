"""Pinned decisions for the December 2026 incremental update to the reviewed crawl."""
import hashlib
import json

from scrape_bfro import ROOT

BASE = ROOT / 'data/analysis/bfro-refresh/full-20260914'
UPDATE = BASE.parent / 'update-20261212'
DATA = UPDATE / 'reviewed-dataset'
ADDED = {
    59849, 78406, 79110, 79580, 82512, 82586, 82613, 82619, 82683, 82698,
    82701, 82711, 82713, 82714, 83680, 84698, 84713, 84780, 84800, 84807,
    84812, 84822, 84826, 84841, 84843, 84864, 84876, 84879, 84880, 84884,
}
REVISED = {29529, 82506}
DATE_CONFLICTS = {59849, 79110, 82586, 82698, 84713, 84822, 84864}


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def check_updates():
    summary = read(UPDATE / 'summary.json')
    assert summary['baseline'] == BASE.name and summary['completed_at'].startswith('2026-12-12')
    assert set(summary['candidates']) == set(summary['linked_new']) == ADDED
    assert set(summary['changed']) == REVISED and not summary['missing']
    assert set(summary['targets']) == set(summary['parsed']) and not summary['kmz_removed']
    assert len(summary['parsed']) == 44
    assert hashlib.sha256((UPDATE / 'fresh-reports.json').read_bytes()).hexdigest() == (
        '6ec1ae43b841478cf7f86d3013b6c4364386a426191abe9ab0f011b787255507')
    assert hashlib.sha256((UPDATE / 'AllReports-live.kmz').read_bytes()).hexdigest() == read(UPDATE / 'live-download.json')['sha256']
    for path in (UPDATE / 'indexes').glob('*.json'):
        provenance = read(path)['provenance']
        assert hashlib.sha256((UPDATE / 'cache' / provenance['snapshot']).read_bytes()).hexdigest() == provenance['sha256']
    for rid in summary['parsed']:
        source = read(UPDATE / 'reports' / f'{rid}.json')
        assert source['bfroReportId'] == rid and source['status'] == 'parsed'
        provenance = source['provenance']
        assert hashlib.sha256((UPDATE / 'cache' / provenance['snapshot']).read_bytes()).hexdigest() == provenance['sha256']
    return summary


def clean_fields(rid, fields):
    # In 13 new pages without a follow-up heading the trailing investigator bio
    # ran into the environment/conditions. The capture retains the entire text.
    fields = dict(fields)
    for key in ('time_and_conditions', 'environment'):
        if key in fields and '\nAbout BFRO Investigator' in fields[key]:
            fields[key] = fields[key].split('\nAbout BFRO Investigator', 1)[0].rstrip()
    if rid == 84812:
        # One UTF-8 apostrophe in a Windows-1252 source page.
        fields['other_witnesses'] = fields['other_witnesses'].replace('\u00e2\u20ac\u2122', '’')
    return fields


def review_date(rid, fields, follow_up, review, kmz):
    if rid == 29529:
        assert review['contextual_decision']['evidence_quote'] in follow_up
        assert review['selected_reported_date']['value'] == '2011-05'
    if rid == 84698:
        quote = 'I felt compelled to share my two stories.'
        assert quote in fields['observed'] and 'The following day' in fields['observed']
        review['contextual_decision'] = dict(reported_value=None, precision='multiple_incidents',
            evidence_field='observed', evidence_quote=quote, verified_event=False,
            reason='Two episodes on successive evenings. The map point describes the second episode.')
        review['selected_reported_date'] = dict(value=None, precision='multiple_incidents',
            basis='contextual_review', independently_verified=False)
    if rid == 84780:
        assert 'November 14th 2026' in fields['date'] and 'February 2009' in fields['other_witnesses']
        review['scope'] = 'The form, observation and pin identify the November 2026 encounter. A separate 2009 story is background.'
    if rid in ADDED:
        value = review['selected_reported_date']['value']
        stamp = kmz.get('timestamp')
        conflict = bool(value and stamp and not stamp.startswith(value))
        assert conflict == (rid in DATE_CONFLICTS), rid
        if conflict:
            review['flags'].append('kmz_date_disagrees_with_report')
            review['kmz_date_disposition'] = 'Use report fields at supported precision. Ignore KMZ timestamps.'
    return review
