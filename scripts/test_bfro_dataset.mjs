import assert from 'node:assert/strict';
import fs from 'node:fs';
import { createHash } from 'node:crypto';
import * as turf from '@turf/turf';
import { filterReports, dateLabel, locationLabel } from '../src/reports.js';

const read = path => JSON.parse(fs.readFileSync(path, 'utf8'));
const run = 'data/analysis/bfro-refresh/full-20260914/';
const update = 'data/analysis/bfro-refresh/update-20261212/';
const browser = process.argv.includes('--staged') ? update + 'browser' : 'public/bfro-reviewed';
const dataset = read(browser + '/index.json');
const summary = read(update + 'summary.json');
const checksum = file => createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const rows = new Map(dataset.reports.map(r => [r.id, r]));
const baseline = read(run + 'checkpoint.json').reports_done;
assert.equal(baseline.length, 5541);
assert.equal(summary.candidates.length, 30);
assert.deepEqual(new Set(rows.keys()), new Set([...baseline, ...summary.candidates]));
assert.equal(rows.size, 5571);
assert.equal(dataset.metadata.with_points, 4429);
assert.equal(dataset.metadata.source_snapshot, '2026-12-12');
assert.deepEqual(dataset.metadata, read(update + 'reviewed-dataset/manifest.json'));
assert.equal(dataset.metadata.analysis_sha256, checksum(update + 'reviewed-dataset/reports.jsonl'));
assert.deepEqual(dataset.metadata.revised_ids, [29529, 82506]);
assert.deepEqual(dataset.metadata.added_ids, summary.candidates);
for (const id of [...summary.candidates, ...summary.changed]) {
  const detail = read(`${browser}/reports/${id}.json`);
  const fresh = read(`${update}reports/${id}.json`);
  assert.equal(detail.provenance.sha256, checksum(update + 'cache/' + fresh.provenance.snapshot));
  assert.equal(detail.observed, fresh.proposed.source_fields.observed);
  assert.equal(detail.follow_up, fresh.proposed.follow_up);
  assert.ok(!Object.values(detail.source_fields).some(value => value.includes('About BFRO Investigator')));
}
assert.deepEqual(summary.candidates.filter(id => !rows.get(id).position), [79580, 82711, 84879, 84880]);
assert.equal(dateLabel(rows.get(29529)), '2011-05');
assert.equal(dateLabel(rows.get(84822)), '1974-10');
assert.equal(dateLabel(rows.get(84864)), '2025-07-03');
assert.equal(dateLabel(rows.get(84698)), 'Multiple incidents');
assert.equal(dateLabel(rows.get(84879)), '2026-12-07');
assert.equal(rows.get(78406).map_status, 'source_reported_site');
assert.equal(read(`${browser}/reports/82586.json`).boundary_rings.length, 0);
assert.equal(dataset.reports.length, rows.size);
assert.equal(rows.get(26767).status, 'archived');
assert.equal(rows.get(26767).position, null);
for (const id of [10734, 15419, 16853]) assert.equal(rows.get(id).position, null);
assert.equal(filterReports(dataset.reports, '', '26767').length, 1);
assert.equal(filterReports(dataset.reports, '', '69304')[0].position, null);
assert.equal(dateLabel(rows.get(69304)), '2021-06-05');
assert.equal(dateLabel(rows.get(11987)), 'Multiple incidents');
assert.equal(dateLabel(rows.get(49896)), 'Date uncertain or unspecified');
assert.match(locationLabel(rows.get(65984)), /accuracy unknown/);
assert.deepEqual(rows.get(65984).position, { lat: 39.680008, lng: -95.696218 });
const locations = read(run + 'location-overrides.proposed.json').reports;
for (const override of locations) {
  const report = read(`${browser}/reports/${override.id}.json`);
  if (override.use_kmz_point === false && !override.replacement_reported_site) assert.equal(report.position, null);
  if (override.use_kmz_boundary === false) assert.equal(report.boundary_rings.length, 0);
  if (override.administrative_location?.country === 'Canada') {
    assert.equal(report.administrative_location.state, null);
    assert.ok(report.region.startsWith('CA-'));
  }
}
const dates = read(run + 'date-overrides.proposed.json').reports;
const corpus = read(update + 'reviewed-dataset/analysis/corpus-review.json');
assert.equal(corpus.dataset_sha256, dataset.metadata.analysis_sha256);
assert.equal(corpus.screened_reports, rows.size);
const supplementalDates = new Map(corpus.supplemental_date_decisions.map(r => [r.id, r]));
for (const decision of dates) {
  const expected = supplementalDates.get(decision.id)?.selected_reported_date ?? decision.reported_date.selected_reported_date;
  assert.deepEqual(rows.get(decision.id).reported_date, expected);
}
assert.equal(rows.get(1796).reported_date.value, null, 'Do not pick a year from alternative recollections');
assert.equal(rows.get(11570).reported_date.precision, 'multiple_incidents');
assert.equal(rows.get(62340).reported_date.value, '1976', 'Use the follow-up-supported year');
assert.equal(rows.get(77373).reported_date.precision, 'year', 'July or August does not support one month');
assert.equal(rows.get(11630).reported_date.value, '1985', 'An uncertain month cannot support May 1');
assert.equal(rows.get(26750).reported_date.value, '2006-04', 'Alternative days must not become one exact day');
assert.equal(rows.get(66063).reported_date.precision, 'multiple_incidents', 'August and September events need a report-wide multiple-event label');
assert.equal(rows.get(35114).reported_date.value, '1988', 'Apply the explicit correction from 1985 to fall 1988');
assert.equal(rows.get(3041).reported_date.value, '1983', 'Follow-up resolves alternative years');
assert.equal(rows.get(6946).reported_date.value, '2003-09-19', 'Preserve the latest explicit correction, not the earlier follow-up date');
assert.equal(rows.get(827).reported_date.value, '2000', 'Two alternative calendar dates do not support choosing July');
assert.equal(rows.get(6478).reported_date.value, '1985', 'Time-and-conditions wording can qualify the month');
assert.equal(rows.get(7670).reported_date.value, '1980-01', 'Follow-up resolves the month differently from the form');
assert.equal(rows.get(4307).reported_date.value, null, 'Time-and-conditions wording can leave the year unresolved');
assert.equal(rows.get(75283).reported_date.precision, 'multiple_incidents');
assert.equal(rows.get(1337).reported_date.value, '1997-06', 'Do not use the newspaper publication date as the encounter date');
assert.equal(rows.get(41427).reported_date.value, null, 'Narrative 1994 conflicts with form year 1993');
assert.equal(rows.get(57358).reported_date.value, null, 'Time field explicitly disclaims the selected year');
assert.equal(rows.get(79819).reported_date.precision, 'multiple_incidents', 'January 16 and 18 are distinct encounters');
assert.equal(rows.get(65589).reported_date.precision, 'day', 'Repeated knocks during one dated hike do not invalidate the day');
assert.equal(rows.get(294).reported_date.precision, 'multiple_incidents', '1974 and 1985 encounters cannot share one report date');
assert.equal(rows.get(3472).reported_date.precision, 'multiple_incidents', 'Three dated incidents must not become a fabricated midpoint date');
assert.equal(rows.get(47471).reported_date.value, '2011-09', 'A separately filed earlier sighting does not erase this report date');
assert.equal(rows.get(5697).reported_date.value, '1972-08', 'A numbered entry in a series can still describe one dated encounter');
assert.equal(rows.get(1299).reported_date.value, null, 'The date a story was heard is not a demonstrated encounter date');
assert.equal(rows.get(1506).reported_date.precision, 'multiple_incidents');
assert.equal(rows.get(683).reported_date.value, null, 'A qualified year in DATE must override a falsely precise YEAR');
assert.equal(rows.get(81169).reported_date.value, '2026-05-19', 'Narrative corroborates the unusually formatted date field');
assert.equal(rows.get(81329).reported_date.value, '2026-07-05');
assert.equal(rows.get(405).reported_date.value, '2000-10-01');
for (const [id, weekday] of [[405, 0], [673, 6], [79920, 0], [81169, 2], [81329, 0]]) {
  assert.equal(new Date(rows.get(id).reported_date.value + 'T00:00:00Z').getUTCDay(), weekday, 'Recovered date must agree with the published weekday');
}
for (const decision of supplementalDates.values()) {
  const detail = read(`${browser}/reports/${decision.id}.json`);
  const text = decision.field === 'follow_up' ? detail.follow_up : detail.source_fields[decision.field];
  assert.ok(text.includes(decision.excerpt), decision.id);
  assert.deepEqual(detail.reported_date, decision.selected_reported_date);
}
const accounts = read(update + 'reviewed-dataset/analysis/corpus-account-groups.json');
const accountIds = accounts.groups.flat();
assert.equal(accountIds.length, 5570);
assert.deepEqual(new Set(accountIds), new Set(dataset.reports.filter(r => r.status === 'current').map(r => r.id)));
assert.ok(accounts.groups.some(ids => ids.includes(6417) && ids.includes(6478)));
assert.ok(accounts.groups.some(ids => ids.includes(446) && ids.includes(20940)));
assert.ok(accounts.groups.some(ids => ids.includes(1551) && ids.includes(2176)));
assert.ok(accounts.groups.some(ids => ids.includes(70) && ids.includes(1603)));
assert.ok(accounts.groups.some(ids => ids.includes(5452) && ids.includes(5453)));
assert.ok(!accounts.groups.some(ids => ids.includes(1299) && ids.includes(1506)), 'Partial passage reuse must not collapse distinct primary accounts');
let rings = 0;
const states = read('data/us-state-boundaries.json');
for (const row of rows.values()) {
  const detail = read(`${browser}/reports/${row.id}.json`);
  assert.equal(detail.id, row.id);
  for (const key of Object.keys(row)) assert.deepEqual(detail[key], row[key], row.id + ' ' + key);
  assert.deepEqual(detail.reported_date, row.reported_date);
  assert.equal(detail.encounter_timestamp, null);
  if (row.position) {
    assert.ok(Number.isFinite(row.position.lat) && Math.abs(row.position.lat) <= 90);
    assert.ok(Number.isFinite(row.position.lng) && Math.abs(row.position.lng) <= 180);
    if (row.region.startsWith('CA-')) {
      const point = turf.point([row.position.lng, row.position.lat]);
      assert.ok(states.every(s => !turf.booleanPointInPolygon(point, turf.feature(s.st_asgeojson.geometry ?? s.st_asgeojson))), row.id);
    }
  }
  for (const ring of detail.boundary_rings) {
    assert.ok(ring.length >= 4);
    assert.ok(ring.every(p => p && Number.isFinite(p.lat) && Math.abs(p.lat) <= 90 && Number.isFinite(p.lng) && Math.abs(p.lng) <= 180));
    assert.deepEqual(ring[0], ring.at(-1));
    assert.ok(new Set(ring.map(p => `${p.lng},${p.lat}`)).size >= 3);
    const polygon = turf.polygon([ring.map(p => [p.lng, p.lat])]);
    assert.ok(turf.area(polygon) > 0);
    assert.equal(turf.kinks(polygon).features.length, 0);
    rings++;
  }
}
assert.equal(filterReports(dataset.reports, 'CA-BC', '').length, 126);
assert.ok(filterReports(dataset.reports, 'WA', '').length > 100);
console.log(`Passed: all ${rows.size} browser records, ${rings} usable rings, reviewed exclusions/dates, Canadian regions, archive and unlocated search.`);
