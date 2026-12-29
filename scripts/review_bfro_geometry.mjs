// Offline review of the queued geometry/state issues. Does not modify app data.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import * as turf from '@turf/turf';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const run = path.join(root, 'data/analysis/bfro-refresh/full-20260914');
const kmzDir = path.join(root, 'data/analysis/bfro-kmz-20260914');
const read = p => JSON.parse(fs.readFileSync(p, 'utf8').replace(/^\uFEFF/, ''));
const states = read(path.join(root, 'data/us-state-boundaries.json')).map(s => ({
  name: s.name, code: s.stusab,
  feature: turf.feature(s.st_asgeojson.geometry ?? s.st_asgeojson),
}));
const byName = new Map(states.map(s => [s.name.toLowerCase(), s]));
const provinceCodes = { 'Alberta': 'AB', 'British Columbia': 'BC', 'Manitoba': 'MB', 'New Brunswick': 'NB', 'Newfoundland and Labrador': 'NL', 'Northwest Territories': 'NT', 'Nova Scotia': 'NS', 'Nunavut': 'NU', 'Ontario': 'ON', 'Prince Edward Island': 'PE', 'Quebec': 'QC', 'Saskatchewan': 'SK', 'Yukon': 'YT' };
// Provider codes observed in the saved BFRO geographic links differ from postal codes.
const bfroProvinceCodes = { 'Alberta': 'CA-AL', 'British Columbia': 'CA-BC', 'Manitoba': 'CA-MN', 'New Brunswick': 'CA-NB', 'Nova Scotia': 'CA-NS', 'Ontario': 'CA-ON', 'Quebec': 'CA-QU', 'Saskatchewan': 'CA-SK', 'Yukon': 'CA-YU' };
const fresh = new Map(read(path.join(kmzDir, 'fresh-reports.json')).map(r => [r.bfroReportId, r]));
const queue = read(path.join(run, 'review-queue.json'));
const listingEvidence = new Map();
for (const file of fs.readdirSync(path.join(run, 'indexes'))) {
  const listing = read(path.join(run, 'indexes', file));
  const url = new URL(listing.url);
  if (url.pathname.toLowerCase() !== '/gdb/show_county_reports.asp') continue;
  const state = url.searchParams.get('state')?.toUpperCase();
  const county = url.searchParams.get('county');
  for (const link of listing.report_links) {
    const evidence = listingEvidence.get(link.id) ?? [];
    evidence.push({ state, county, url: listing.url, snapshot: listing.provenance.snapshot });
    listingEvidence.set(link.id, evidence);
  }
}

export function validateRing(ring) {
  if (!Array.isArray(ring) || ring.length < 4) return 'too_few_vertices';
  if (ring.some(p => !p || !Number.isFinite(p.lat) || !Number.isFinite(p.lng) || Math.abs(p.lat) > 90 || Math.abs(p.lng) > 180)) return 'invalid_vertex';
  if (ring[0].lat !== ring.at(-1).lat || ring[0].lng !== ring.at(-1).lng) return 'unclosed_ring';
  if (new Set(ring.map(p => `${p.lng},${p.lat}`)).size < 3) return 'degenerate_ring';
  const poly = turf.polygon([ring.map(p => [p.lng, p.lat])]);
  if (turf.area(poly) < 1e-6) return 'zero_area';
  if (turf.kinks(poly).features.length) return 'self_intersection';
  return null;
}

function review(row) {
  const kmz = fresh.get(row.id);
  const report = read(path.join(run, 'reports', `${row.id}.json`));
  const fields = report.proposed?.source_fields ?? {};
  const published = byName.get(fields.state?.toLowerCase());
  const regionCode = published?.code ?? (fields.country === 'Canada' ? provinceCodes[fields.province] : null);
  const listingCode = published?.code ?? bfroProvinceCodes[fields.province];
  const point = kmz?.position ? turf.point([kmz.position.lng, kmz.position.lat]) : null;
  const containingStates = point ? states.filter(s => turf.booleanPointInPolygon(point, s.feature)).map(s => s.code) : [];
  const rings = (kmz?.boundary_rings ?? []).map(ring => {
    const error = validateRing(ring);
    const feature = error ? null : turf.polygon([ring.map(p => [p.lng, p.lat])]);
    const intersection = feature && published ? turf.intersect(turf.featureCollection([feature, published.feature])) : null;
    return { error, area_km2: feature ? turf.area(feature) / 1e6 : null,
      contains_kmz_point: feature && point ? turf.booleanPointInPolygon(point, feature) : null,
      bbox: feature ? turf.bbox(feature) : null,
      fraction_in_published_state: feature && published ? (intersection ? turf.area(intersection) / turf.area(feature) : 0) : null,
      intersects_published_state: feature && published ? turf.booleanIntersects(feature, published.feature) : null };
  });
  let distanceToPublishedState = null;
  if (point && published) {
    if (containingStates.includes(published.code)) distanceToPublishedState = 0;
    else {
      const polygons = published.feature.geometry.type === 'Polygon' ? [published.feature.geometry.coordinates] : published.feature.geometry.coordinates;
      distanceToPublishedState = Math.min(...polygons.flatMap(poly => poly.map(ring => turf.pointToLineDistance(point, turf.lineString(ring), { units: 'kilometers' }))));
    }
  }
  const countyListings = listingEvidence.get(row.id) ?? [];
  const matchListings = listingCode ? countyListings.filter(l => l.state === listingCode) : [];
  const stateIssue = row.issues.find(i => i.kind === 'state_source_conflict');
  const provinceIssue = row.issues.find(i => i.kind === 'country_province_source_conflict');
  let category = null;
  if (stateIssue) {
    if (!point) category = 'invalid_point';
    else if (containingStates.includes(published?.code)) category = 'point_matches_published_state';
    else if (rings.some(r => r.intersects_published_state)) category = 'approximate_boundary_reaches_published_state';
    else if (distanceToPublishedState !== null && distanceToPublishedState <= 1) category = 'near_state_border';
    else if (!containingStates.length) category = 'point_outside_us_state_polygons';
    else category = 'point_in_different_state';
  }
  if (provinceIssue) category = 'canadian_report_assigned_to_us_state';
  return {
    id: row.id, source_url: row.source_url, source_snapshot: report.provenance?.snapshot,
    queued_issues: row.issues.map(i => i.kind), published_state: fields.state ?? null,
    published_country: fields.country ?? (published ? 'United States' : null),
    published_province: fields.province ?? null, published_region_code: regionCode,
    published_state_code: published?.code ?? null, published_county: fields.county ?? null,
    source_location_details: fields.location_details ?? null, nearest_town: fields.nearest_town ?? null,
    source_environment: fields.environment ?? null,
    original_app_state: stateIssue?.evidence.app ?? provinceIssue?.evidence.app_state ?? report.existing?.[0]?.state ?? null,
    raw_kmz_coordinates: kmz?.raw_point_coordinates, point: kmz?.position ?? null,
    point_containing_states: containingStates, distance_to_published_state_km: distanceToPublishedState,
    boundary_validation: rings, state_diagnostic_category: category,
    county_listings: countyListings, matching_county_listing_count: matchListings.length,
    conflicting_county_listing_states: [...new Set(countyListings.filter(l => l.state !== listingCode).map(l => l.state))],
  };
}

const boundaryFindings = [];
for (const record of fresh.values()) {
  const errors = record.boundary_rings.map((ring, index) => ({ index, error: validateRing(ring) })).filter(r => r.error);
  if (errors.length) boundaryFindings.push({ id: record.bfroReportId, errors });
}
fs.writeFileSync(path.join(run, 'boundary-validation.json'), JSON.stringify({ reports_checked: fresh.size, invalid_boundaries: boundaryFindings }, null, 2));
const selection = new Map(queue.reports.filter(r => r.issues.some(i => ['invalid_kmz_point', 'invalid_kmz_boundary', 'state_source_conflict', 'country_province_source_conflict'].includes(i.kind))).map(r => [r.id, structuredClone(r)]));
for (const finding of boundaryFindings) {
  const row = selection.get(finding.id) ?? { id: finding.id, source_url: `https://www.bfro.net/GDB/show_report.asp?id=${finding.id}`, issues: [] };
  if (!row.issues.some(i => i.kind === 'invalid_kmz_boundary')) row.issues.push({ kind: 'invalid_kmz_boundary', evidence: finding });
  selection.set(finding.id, row);
}
const selected = [...selection.values()];
const rows = selected.map(review);
const explicitPoints = {
  65984: { lat: 39.680008, lng: -95.696218, role: 'reported_site', interpretation: 'Explicit Location on Map value; suitable as a source-attributed location with unknown accuracy, not a verified subject position.' },
  69304: { lat: 40.0805130, lng: -81.5146460, role: 'observer_location', interpretation: 'Witness explicitly locates the boat; sound originated south of it. Do not use this as the sound-source position.' },
  39080: { lat: 30 + 42/60 + 18.54/3600, lng: -(82 + 2/60 + 16.20/3600), role: 'context_location', interpretation: 'DMS conversion from the location field. Witnesses were on the Florida bank and the subject across the river. A single coordinate does not settle the observer/subject or state distinction.' },
};
for (const row of rows) if (explicitPoints[row.id]) {
  const candidate = explicitPoints[row.id];
  row.explicit_source_coordinate = { ...candidate, source_field: 'location_details', source_text: row.source_location_details,
    containing_us_states: states.filter(s => turf.booleanPointInPolygon(turf.point([candidate.lng, candidate.lat]), s.feature)).map(s => s.code),
    distance_from_kmz_point_km: row.point ? turf.distance(turf.point([candidate.lng, candidate.lat]), turf.point([row.point.lng, row.point.lat])) : null };
}
const counts = {};
for (const r of rows) if (r.state_diagnostic_category) counts[r.state_diagnostic_category] = (counts[r.state_diagnostic_category] ?? 0) + 1;
fs.writeFileSync(path.join(run, 'geometry-state-evidence.json'), JSON.stringify({ generated_at: new Date().toISOString(), reports: rows, state_category_counts: counts }, null, 2));
console.log(JSON.stringify({ reports: rows.length, state_category_counts: counts, uncorroborated_state_ids: rows.filter(r => r.state_diagnostic_category && !r.matching_county_listing_count).map(r => r.id) }, null, 2));
