"""Offline date/source-gap review. Outputs proposals, never edits app/source data.

Normalized values describe published fields, not independently verified events.
Ambiguous text and contradictions are retained rather than coerced to timestamps.
"""
import calendar
import json
import re
from collections import Counter
from datetime import date, datetime, timezone

from pull_bfro_full import ROOT, save
from bfro_date_batch_decisions import BATCH_DECISIONS

MONTHS = {name.lower(): i for i, name in enumerate(calendar.month_name) if name}
MONTHS.update({name.lower(): i for i, name in enumerate(calendar.month_abbr) if name})
MONTHS['sept'] = 9
WEEKDAY = r'(?:(?:mon|tue|tues|wed|wednes|thu|thur|thurs|fri|sat|sun)(?:day)?[.,]?\s*)?'

# Contextual decisions checked against saved prose, with assertions on evidence.
# Values are reported dates; they do not establish that an encounter occurred.
CONTEXT = {
    15885: ('1995-07-04', 'day', 'observed', 'My incident occurred on the 4th of july in 1995', 'Narrative corroborates the day, month and year.'),
    69304: ('2021-06-05', 'day', 'observed', 'Earlier this evening (6-5-21)', 'Narrative corroborates June 5; YEAR contains a different full date.'),
    63381: ('2017-12-01', 'day', 'follow_up', 'they updated the date they previously entered on submitted report', 'Investigator explicitly records a corrected date. DATE and KMZ calendar date agree; MONTH is stale.'),
    79000: ('2023-06-20', 'day', 'follow_up', "The witness's sighting took place in the summer of 2023.", 'Follow-up supports 2023 over YEAR=2025. June 20 is from DATE and agrees with the KMZ; the follow-up corroborates the year only.'),
    29529: ('2011-05', 'month', 'follow_up', 'On a particular morning of May 2011', 'Follow-up corroborates May; discard conflicting April day/date.'),
    2856: ('1973-05', 'month', 'observed', 'In may of 1973', 'Narrative corroborates month/year, not DATE=February 21, 2004.'),
    13288: ('2000-10', 'month', 'observed', 'It was October 2000.', 'Narrative corroborates October 2000; do not carry over day 15 from 2004.'),
    19917: ('1978-10', 'month', 'observed', 'in Ashland Wisconson in 1978', 'Narrative supports 1978 and follow-up says that October; day unknown.'),
    23691: ('1981-07', 'month', 'observed', '0100, July, 1981', 'Narrative supports July 1981, not the full DATE in 2008.'),
    43911: ('1974-08', 'month', 'observed', 'August 1974 I and my three friends', 'Narrative supports August over September; day unknown.'),
    45566: ('2014-12', 'month', 'observed', 'On December 2014', 'Narrative supports December 2014; do not retain day 15 from DATE in 2013.'),
    69553: ('2017-08', 'month', 'observed', 'I do not remember the exact date only it was late August.', 'Narrative supports late August 2017; no exact day.'),
    24137: ('2000-11', 'month', 'observed', 'I think it was the 16th of November', 'Keep November 16 as a tentative day in raw wording; use month precision for analysis.'),
    11987: (None, 'multiple_incidents', 'observed', '[Second incident:]', 'Separate late April 2005 and late May 2005 incidents; no single date represents this report.'),
    16870: (None, 'unresolved', 'observed', 'My experiece happened in the fall of 1998.', 'YEAR says 1997, narrative says fall 1998, DATE says 2006. Preserve competing dates without selecting one.'),
    51821: (None, 'multiple_incidents', 'observed', '12-6-2014 to 10-2015', 'Repeated activity and a further April 2016 encounter; do not collapse to one day.'),
    72081: (None, 'multiple_incidents', 'observed', 'This has been going for the last couple weeks.', 'Recurring activity across winter 2021-22; DATE is not a demonstrated date for every incident.'),
    7062: ('2002-11-21', 'day', 'observed', 'My sighting happened on November 21, 2002', 'Narrative corroborates published date; approximation concerns time of day.'),
    9312: ('2004-08-31', 'day', 'follow_up', 'the night of 31 August 2004', 'Follow-up corroborates reported day; approximate time does not qualify the date.'),
    9642: ('2004-04-02', 'day', 'observed', 'On Friday, April 2, 2004', 'Narrative corroborates the published date.'),
    9840: ('2004-11-18', 'day', 'observed', 'On November 18, 2004', 'Narrative corroborates date; approximately refers to time.'),
    9869: ('2004-11-23', 'day', 'follow_up', 'the encounter which happened on 23 November 2004', 'Follow-up corroborates reported date.'),
    11886: ('2005-06-12', 'day', 'observed', 'Today is June 12 2005.', 'Narrative describes same-day experience.'),
    12314: ('2005-08-04', 'day', 'observed', 'On Thursday August 4, 2005', 'Narrative corroborates published date.'),
    16604: ('2006-04-29', 'day', 'observed', 'April 29 2006', 'Narrative corroborates published date.'),
    16994: ('1996-05-23', 'day', 'observed', '23rd, May 1996 at or around noon', 'Narrative places two observations on the same day; approximate time only.'),
    18943: ('2007-04-24', 'day', 'follow_up', 'in the early morning hours of 4/24/2007', 'Follow-up corroborates published date.'),
    18958: ('2006-11-07', 'day', 'observed', 'Incounter happened on 7th of November 2006.', 'Narrative distinguishes encounter date from later writing date.'),
    21165: ('2007-08-23', 'day', 'observed', 'Today, August 23, 2007', 'Narrative corroborates published date.'),
    21354: ('2005-08-05', 'day', 'follow_up', 'in the early morning hours of August 5, 2005', 'Follow-up corroborates date; uncertainty concerns location.'),
    23768: ('1991-05-18', 'day', 'observed', 'On May 18, 1991', 'Narrative corroborates published date.'),
    24277: ('2008-07-25', 'day', 'observed', 'Friday, July 25th, 2008', 'Narrative and follow-up corroborate reported date.'),
    26277: ('2009-07-14', 'day', 'observed', 'tonight (July 14, 2009)', 'Narrative corroborates date; about refers to time.'),
    26617: ('2006-10-21', 'day', 'observed', 'On Saturday, October 21, 2006', 'Narrative corroborates encounter date; later April is a television recollection.'),
    27966: ('2010-06-30', 'day', 'observed', 'The first night we stayed at the resort, June 30, 2010', 'Narrative corroborates reported date.'),
    45296: ('2014-06-08', 'day', 'time_and_conditions', 'Today Sunday 6/8/2014', 'Time-and-conditions field independently repeats the reported date.'),
    57781: ('2016-02-25', 'day', 'observed', 'Early on the morning of February 25th (a Thursday)', 'Narrative distinguishes encounter day from departure February 24, 2016.'),
    63981: ('2019-12-20', 'day', 'observed', 'on 12/20/2019', 'Narrative corroborates date; around refers to time.'),
    75464: ('2023-01-22', 'day', 'follow_up', 'on Sunday, January 22, 2023', 'Follow-up corroborates reported date and separates investigator visit.'),
    79360: ('2022-11-05', 'day', 'observed', 'On November 5, 2022', 'Narrative corroborates date; other uncertainty concerns interpretation.'),
    9862: ('2004-05', 'month', 'observed', 'Not clearly remembering which day, but it was early May', 'Explicit day uncertainty; do not use DATE=2nd as an exact date.'),
    50856: ('2010-09', 'month', 'observed', 'It was on or about September 4, 2010.', 'Approximate day retained in raw wording; month-only analysis value.'),
    15615: (None, 'unresolved', 'observed', 'maybe December 1979 or January 1980', 'Narrative crosses year boundary; do not select December 15, 1979.'),
    26746: (None, 'unresolved', 'observed', "I'm thinking either 1997 or 98", 'Year and day uncertain; keep alternatives rather than precise September 15.'),
    45041: (None, 'unresolved', 'observed', 'That would have been in about 1974.', 'Approximate year cannot support an exact July 23 date.'),
    47249: (None, 'unresolved', 'observed', 'It was late July or early August', 'Narrative contradicts precise July 12; retain month alternatives.'),
    8121: (None, 'unresolved', 'follow_up', 'before the 2002 sighting', 'Follow-up references 2002 while YEAR says 2003; withhold exact date.'),
    25082: (None, 'unresolved', 'follow_up', 'what they had heard back in 1968', 'Narrative says late August 1967 while follow-up says 1968; preserve conflict.'),
    21660: (None, 'multiple_incidents', 'time_and_conditions', '2nd incident was summer, 1981', 'Report includes winter tracks and a later summer 1981 incident.'),
    6814: (None, 'multiple_incidents', 'observed', 'On June 19th', 'Several June 2003 incidents; first day is approximate.'),
    9654: (None, 'multiple_incidents', 'observed', 'The second incident happened the next day (1-July).', 'Several incidents cross June/July boundary; preserve individual descriptions.'),
    13674: (None, 'multiple_incidents', 'follow_up', 'The second incident occured in April of 1980.', 'Report includes summer 1968 and April 1980 encounters.'),
    28381: (None, 'multiple_incidents', 'observed', 'On June 17th', 'Narrative describes June 15 and June 17, 2010 incidents.'),
    37793: (None, 'multiple_incidents', 'observed', 'Then on Nov.27th, 2012', 'Multiple years of activity; final narrative incident also differs from DATE=November 26.'),
    44849: (None, 'multiple_incidents', 'follow_up', 'The first sighting was in 2011', 'Follow-up describes separate 2011 and April 2014 sightings.'),
    63140: (None, 'multiple_incidents', 'observed', "I had two experience's", 'Two experiences in 2007; DATE contains July 2019. Do not assign one exact date.'),
}


CONTEXT.update(BATCH_DECISIONS)


def normalize(fields):
    raw = {k: fields.get(k) for k in ('year', 'season', 'month', 'date')}
    year_text = (raw['year'] or '').strip()
    month_text = (raw['month'] or '').strip().lower()
    day_text = (raw['date'] or '').strip()
    year = int(year_text) if re.fullmatch(r'\d{4}', year_text) else None
    month = MONTHS.get(month_text)
    day = None
    flags, components = [], {}
    if not year:
        flags.append('year_missing_or_qualified')
    if raw['month'] and not month:
        flags.append('unparsed_month')
    simple = re.fullmatch(r'(\d{1,2})(?:st|nd|rd|th)?', day_text, re.I)
    if simple:
        day = int(simple[1])
    else:
        # Full numeric dates are interpreted month/day/year only when month/day
        # are independently corroborated or the order is unambiguous.
        numeric = re.fullmatch(WEEKDAY + r'(\d{1,2})[/-](\d{1,2})[/-](\d{2}|\d{4})', day_text, re.I)
        named = re.fullmatch(WEEKDAY + r'([A-Za-z]+)\.?\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s*(\d{4}))?', day_text, re.I)
        month_year = re.fullmatch(r'(\d{1,2}|[A-Za-z]+)[/ ,]+(\d{4})', day_text)
        if numeric:
            m, d, y = map(int, numeric.groups())
            if len(numeric[3]) == 2:
                if year and year % 100 == y:
                    y = year
                else:
                    flags.append('two_digit_year_not_corroborated')
                    y = None
            components = {'year': y, 'month': m, 'day': d}
            if m <= 12 and d <= 12 and m != d and month != m:
                flags.append('numeric_date_order_not_corroborated')
        elif named and named[1].lower() in MONTHS:
            components = {'year': int(named[3]) if named[3] else None,
                          'month': MONTHS[named[1].lower()], 'day': int(named[2])}
        elif month_year:
            m = int(month_year[1]) if month_year[1].isdigit() else MONTHS.get(month_year[1].lower())
            components = {'year': int(month_year[2]), 'month': m, 'day': None}
        elif re.fullmatch(r'\d{4}', day_text):
            components = {'year': int(day_text), 'month': None, 'day': None}
        elif day_text:
            flags.append('day_missing_or_qualified')
    if components:
        for key, value in [('year', year), ('month', month)]:
            if value and components.get(key) and value != components[key]:
                flags.append('conflicting_source_' + key)
        # Do not override a qualified year with the year in another field.
        if not flags:
            year = year or components.get('year')
            month = month or components.get('month')
            day = components.get('day')
    if day is not None:
        if not 1 <= day <= 31 or (year and month and day > calendar.monthrange(year, month)[1]):
            flags.append('impossible_calendar_day')
    blocking = any(f != 'day_missing_or_qualified' for f in flags)
    value, precision = None, 'unresolved'
    if not blocking and year:
        value, precision = f'{year:04d}', 'year'
        if month:
            value, precision = f'{year:04d}-{month:02d}', 'month'
            if day is not None and not flags:
                value, precision = date(year, month, day).isoformat(), 'day'
    return {'raw': raw, 'normalized_published_value': value, 'precision': precision,
            'date_field_components': components, 'flags': flags,
            'interpretation': 'published fields only; not an independently verified encounter date',
            'encounter_time': None, 'timezone': None}


def effective_date(result):
    """Explicit selection prevents a null contextual decision falling back to a guess."""
    contextual = result.get('contextual_decision')
    if contextual is not None:
        return {'value': contextual['reported_value'], 'precision': contextual['precision'],
                'basis': 'contextual_review', 'independently_verified': False}
    return {'value': result['normalized_published_value'], 'precision': result['precision'],
            'basis': 'published_fields_only', 'independently_verified': False}


def main():
    root = ROOT / 'data/analysis/bfro-refresh/full-20260914'
    queue = json.loads((root / 'review-queue.json').read_text(encoding='utf-8'))
    progress = json.loads((root / 'review-queue-progress.json').read_text(encoding='utf-8'))
    ledger, proposals, gaps = [], [], []
    for row in queue['reports']:
        record = json.loads((root / row['local_record']).read_text(encoding='utf-8'))
        proposed = record.get('proposed') or {}
        for issue in row['issues']:
            if issue['kind'] == 'date_source_conflict':
                result = normalize(proposed['source_fields'])
                # Preserve relevant prose for follow-up; heuristic flags are
                # explicitly screening signals, not semantic adjudications.
                excerpts = []
                for name, prose in [('observed', proposed['source_fields'].get('observed', '')),
                                    ('time_and_conditions', proposed['source_fields'].get('time_and_conditions', '')),
                                    ('follow_up', proposed.get('follow_up', ''))]:
                    for line in re.split(r'(?<=[.!?])\s+|\n+', prose or ''):
                        if re.search(r'\b(?:18|19|20)\d{2}\b|\b(?:january|february|march|april|may|june|july|august|september|october|november|december)\b', line, re.I):
                            excerpts.append({'field': name, 'text': line})
                result['prose_screening_flags'] = []
                text = '\n'.join(x['text'] for x in excerpts)
                if re.search(r'\b(?:think|believe|approximately|around|sometime|not sure|early|late|about)\b', text, re.I):
                    result['prose_screening_flags'].append('possible_date_uncertainty_in_prose')
                if re.search(r'\b(?:first incident|second incident|several occasions|multiple sightings|both incidents)\b', proposed.get('report_text', ''), re.I):
                    result['prose_screening_flags'].append('possible_multiple_incidents')
                result['contextual_decision'] = None
                if row['id'] in CONTEXT:
                    value, precision, field, quote, reason = CONTEXT[row['id']]
                    prose = proposed.get('follow_up', '') if field == 'follow_up' else proposed['source_fields'].get(field, '')
                    assert quote in prose, (row['id'], quote)
                    result['contextual_decision'] = {'reported_value': value, 'precision': precision,
                        'evidence_field': field, 'evidence_quote': quote, 'reason': reason,
                        'verified_event': False}
                # Missing days already have a safe month/year representation.
                # Do not turn absence of precision into a demand to invent it.
                result['requires_contextual_review_for_exact_date'] = (
                    result['contextual_decision'] is None and (
                        any('conflicting_source_' in f for f in result['flags']) or
                        (result['precision'] == 'day' and bool(result['prose_screening_flags'])) or
                        'possible_multiple_incidents' in result['prose_screening_flags']))
                result['selected_reported_date'] = effective_date(result)
                ledger.append({'id': row['id'], 'source_url': row['source_url'],
                    'provenance': record['provenance'], 'kmz_timestamp': issue['evidence']['kmz'],
                    'original_mismatched_parts': issue['evidence']['mismatched_parts'],
                    'date_review': result, 'date_context_excerpts': excerpts,
                    'decision': 'retain_raw_dates_and_use_contextual_decision' if result['contextual_decision'] else 'retain_published_wording_and_withhold_conflicting_kmz_timestamp',
                    'review_method': 'contextual source-passage review with retained evidence' if result['contextual_decision'] else 'deterministic field validation and prose screening; not exhaustive narrative adjudication',
                    'application_status': 'not_applied'})
                proposals.append({'id': row['id'], 'use_kmz_encounter_timestamp': False,
                    'reported_date': result, 'original_kmz_timestamp': issue['evidence']['kmz'],
                    'application_status': 'not_applied'})
            elif issue['kind'] in ('missing_published_field', 'source_report_unavailable'):
                gaps.append({'id': row['id'], 'kind': issue['kind'], 'source_url': row['source_url'],
                    'provenance': record.get('provenance'), 'evidence': issue['evidence'],
                    'decision': 'retain_archived_record_mark_current_source_unavailable' if issue['kind'] == 'source_report_unavailable'
                                else 'preserve_missing_fields_as_null_do_not_infer',
                    'application_status': 'not_applied'})
    stats = {'date_conflicts_processed': len(ledger),
             'published_field_precision': dict(Counter(x['date_review']['precision'] for x in ledger)),
             'source_field_flags': dict(Counter(f for x in ledger for f in x['date_review']['flags'])),
             'prose_screening_reports': sum(bool(x['date_review']['prose_screening_flags']) for x in ledger),
             'source_gap_decisions': len(gaps)}
    stats['contextual_decisions'] = sum(x['date_review']['contextual_decision'] is not None for x in ledger)
    stats['contextual_outcomes'] = dict(Counter(x['date_review']['contextual_decision']['precision'] for x in ledger if x['date_review']['contextual_decision']))
    stats['batch_reports_reviewed'] = len(BATCH_DECISIONS)
    stats['batch_outcomes'] = dict(Counter(v[1] for v in BATCH_DECISIONS.values()))
    followup = [x for x in ledger if x['date_review']['requires_contextual_review_for_exact_date']]
    stats['contextual_followup_reports'] = len(followup)
    save(root / 'date-review-decisions.json', {'generated_at': datetime.now(timezone.utc).isoformat(), 'stats': stats, 'reports': ledger})
    save(root / 'date-overrides.proposed.json', {'application_status': 'not_applied',
        'instructions': 'Preserve raw wording, season, uncertainty and KMZ provenance. Normalized published fields are metadata, not verified exact dates. Never fill missing days with 1 or carry forward noon UTC. Prose flags require contextual review before precise encounter-date analysis.',
        'reports': proposals})
    save(root / 'source-gap-decisions.json', {'reports': gaps})
    save(root / 'date-context-followup.json', {'purpose': 'Contextual follow-up required before promoting these metadata candidates to precise encounter dates. Some uncertainty cannot be resolved from the source.',
        'report_count': len(followup), 'reports': followup})
    # A handling decision closes queue triage, not historical uncertainty.
    ids = {x['id'] for x in ledger}
    gap_keys = {(x['id'], x['kind']) for x in gaps}
    for row in progress['reports']:
        for issue in row['issues']:
            if (issue['kind'] == 'date_source_conflict' and row['id'] in ids) or (row['id'], issue['kind']) in gap_keys:
                issue['review_status'] = 'handling_decision_recorded'
    pending = [r for r in progress['reports'] if any(i['review_status'] == 'pending' for i in r['issues'])]
    progress['stats'].update(date_review=stats, remaining_queue_reports=len(pending),
        remaining_issue_counts=dict(Counter(i['kind'] for r in pending for i in r['issues'] if i['review_status'] == 'pending')))
    progress['stats']['date_context_followup_reports'] = len(followup)
    progress['stats']['review_disposition_status'] = 'complete' if not pending and not followup else 'in_progress'
    save(root / 'review-queue-progress.json', progress)
    precision_rows = '\n'.join(f'| {key} | {value} |' for key, value in stats['published_field_precision'].items())
    context_rows = '\n'.join(f"| {rid} | {v[0] or v[1]} | {v[4]} |" for rid, v in CONTEXT.items())
    summary = f'''# BFRO date and source-gap review

## Result

All **{len(ledger)} queued date conflicts** now have a proposed handling decision. This pass used deterministic field validation across the batch and contextual reading for **{stats['contextual_decisions']} selected reports**. It is not an exhaustive narrative review or independent verification of encounter dates.

**Nothing has been applied to app data. No new website requests were made.**

## Date precision

The structured published fields normalize as follows, before contextual exceptions:

| Precision | Reports |
| --- | ---: |
{precision_rows}

A day-level value means the published fields contain a parseable calendar date. It does not establish that the witness remembered an exact date. Missing days are never replaced with the first of the month. Seasons, ranges, approximate wording, source contradictions and original KMZ timestamps remain available.

The 52 unresolved field normalizations include qualified years and contradictory fields; no single normalized value was invented. Contextual exceptions below supersede a field-only candidate for downstream use.

All proposed encounter time/timezone fields remain null: the KMZ's uniform noon UTC timestamp is not an observed encounter time. Date-only values do not imply midnight or noon in any timezone.

## Contextual decisions

| Report | Proposed reported date | Evidence and limits |
| --- | --- | --- |
{context_rows}

The live page is not invariably more accurate than the KMZ. In report 63381, the investigator explicitly records a date correction that agrees with the KMZ. In report 79000, the follow-up supports 2023 rather than the YEAR field's 2025. Conversely, several reports contain much later dates in DATE than the encounters described in their narratives. Those later dates are not automatically treated as submission dates without evidence.

## Contextual queue status

**{len(followup)} reports** remain in `date-context-followup.json`: contradictory fields, potentially uncertain day-level candidates, or possible multiple incidents. Prose screening is deliberately conservative and can include unrelated dates. These candidates must not be promoted to verified exact encounter dates. Reports with only a year/month or qualified raw text can be retained at that precision without guessing additional detail.

The final four batches covered {len(BATCH_DECISIONS)} reports. Their dispositions are: {json.dumps(stats['batch_outcomes'])}. A completed unresolved disposition means the saved evidence does not justify choosing one date; multiple-incident dispositions preserve individual descriptions without a single report-wide date. They are not pending reviews.

The original queue now has handling decisions, but this does not mean every underlying uncertainty is resolved. Location exclusions and unresolved coordinates from the previous review still apply.

## Source gaps

The 47 published-field gaps remain missing: 46 missing/blank observation fields and one blank year. Report 26767 remains archived and marked unavailable in the current source. No text or dates were fabricated to fill these gaps; no extra retry requests were made.

## Files

- `date-review-decisions.json`: all 698 decisions, raw fields, snapshot provenance, and prose excerpts.
- `date-overrides.proposed.json`: proposed date handling, never applied automatically.
- `date-context-followup.json`: remaining contextual checks before precise-date analysis.
- `source-gap-decisions.json`: 47 field-gap decisions and one unavailable-report decision.
- `review-queue-progress.json`: previous location decisions plus this date/source-gap pass.

For analysis, use `selected_reported_date`. It explicitly respects contextual decisions, including null dates for unresolved/multiple-incident reports. Never fall back from that null to `normalized_published_value` or the KMZ timestamp. Field-only selections remain published metadata, not narrative-validated dates. Retain unresolved records in text searches and totals with unknown date; do not silently exclude them or assign artificial dates.
'''
    (root / 'DATE-REVIEW.md').write_text(summary, encoding='utf-8')
    print(json.dumps(stats, indent=2))


if __name__ == '__main__':
    main()
