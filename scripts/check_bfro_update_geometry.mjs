// Offline only. Run after update_bfro.py, e.g.
// node scripts/check_bfro_update_geometry.mjs update-20261212
// New or altered evidence defaults to list-only pending a new contextual decision.
import { createHash } from 'node:crypto'
import { readFileSync, readdirSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import * as turf from '@turf/turf'

const name = process.argv[2] || 'update-20261212'
if (!/^update-\d{8}(?:-\d+)?$/.test(name)) throw Error('Expected update-YYYYMMDD or update-YYYYMMDD-N')
const root = fileURLToPath(new URL('../', import.meta.url))
const run = join(root, 'data/analysis/bfro-refresh', name)
const read = path => JSON.parse(readFileSync(path, 'utf8').replace(/^\uFEFF/, ''))
const sha = input => createHash('sha256').update(input).digest('hex')
const summary = read(join(run, 'summary.json'))
if (!summary.completed_at || summary.baseline !== 'full-20260914') throw Error('Expected a complete update against full-20260914')
const states = read(join(root, 'data/us-state-boundaries.json')).map(s => ({
  name: s.name, code: s.stusab, shape: turf.feature(s.st_asgeojson.geometry ?? s.st_asgeojson),
}))
const provinces = read(join(root, 'src/atlas/map/borders.json')).regions.filter(r => r.country === 'CA')
const directory = join(run, 'indexes')
const listings = readdirSync(directory).filter(f => f.endsWith('.json')).map(f => read(join(directory, f)))
  .filter(r => new URL(r.url).pathname.toLowerCase() === '/gdb/show_county_reports.asp')
function index(path) {
  const rows = read(path)
  const map = new Map(rows.map(r => [r.bfroReportId, r]))
  if (rows.length !== map.size) throw Error('Duplicate BFRO placemark in ' + path)
  return map
}
const previous = index(join(root, 'data/analysis/bfro-kmz-20260914/fresh-reports.json'))
const fresh = index(join(run, 'fresh-reports.json'))
const geometry = r => JSON.stringify([r?.position, r?.boundary_rings])
const changed = [...new Set([...previous.keys(), ...fresh.keys()])].filter(id =>
  !summary.candidates.includes(id) && geometry(previous.get(id)) !== geometry(fresh.get(id)))
const ids = [...new Set([...summary.candidates, ...changed])].sort((a, b) => a - b)
const point = (lat, lng) => ({ lat, lng })
const xy = p => [p.lng, p.lat]
const valid = p => p && Number.isFinite(p.lng) && Number.isFinite(p.lat) && Math.abs(p.lng) <= 180 && Math.abs(p.lat) <= 90
const dms = (d, m, s) => d + m / 60 + s / 3600

// Each short fingerprint binds the reading of location details, observation and
// follow-up to the full parsed report and its KMZ geometry. Do not automatically
// carry these decisions over to changed narratives, points or boundaries.
const decisions = {
  59849: ['8c881f90d0a344', 'Mine Creek Battlefield trails. The location field gives DMS coordinates within the same general park area.', {
    site: point(dms(38, 8, 8.27), -dms(94, 43, 26.14)),
  }],
  78406: ['de0ce0101b75a4', 'No KMZ geometry. Investigator explicitly labels the Stowe coordinate as the approximate incident location.', {
    replacement: point(44.486440, -72.738520),
  }],
  79110: ['f21ad5ba37d7bf', 'The location field falls inside the KMZ area near the Troy railway and farm field. Retain the area and its approximate center.', {
    site: point(40.0628401, -84.2014098),
  }],
  79580: ['28c4064b42e548', 'Private property. Both the location field and the follow-up explicitly discourage access. Withhold the small parcel-level area and point.', { hold: true }],
  82512: ['a13b773834d300', 'The River Road account and follow-up agree on the Howardstown Road area. Retain the approximate location of the encounter.'],
  82586: ['7bfca1c48e11f0', 'Investigator gives an approximate Rapidan River site near the KMZ center but outside its narrow rectangle. Withhold the misleading boundary.', {
    site: point(38.437538, -78.367099), noBoundary: true,
  }],
  82613: ['f9a445337e2d0d', 'The Hoh River account distinguishes the morning hunt at Oil City from the later park road encounter. Retain the KMZ area for the latter.'],
  82619: ['c897d14b9770dd', 'Diamond Bay on Lake Norfork appears in both description and narrative. The position represents the reported area of hearing the howls.'],
  82683: ['5f0e7f29c9946d', 'Route 542 by Loveland Lane is identified in the account and location field. The nearest road field says Jackson. Keep the BFRO crossing area as approximate.'],
  82698: ['32daec1f4d55cb', 'Both explicit GPS pairs agree closely with the Devil Canyon placemark.', {
    site: point(34.219810964751154, -117.33982742198751), corroboration: point(34.21983995539393, -117.33986248200914),
  }],
  82701: ['c60f3f0265b1f1', 'Location and account agree on the Route 993 crossing at the Larimer sewage plant despite differing creek names.'],
  82711: ['3ad8f512c71e58', 'Investigator explicitly places the witnesses here and the figure across the canyon. Withhold the matching KMZ observer point.', {
    hold: true, context: point(38.852476, -104.940108), role: 'observer_location',
  }],
  82713: ['bf9810b9642389', 'Port Hardy highway corridor on Vancouver Island. The province listing and generalized British Columbia outline agree.'],
  82714: ['7bc7ae54eb1d42', 'The account identifies the Blackpoint Wildlife Drive intersection. Treat the placemark as the general area of the reported sighting.'],
  83680: ['a93ae3d53c418f', 'Published coordinates match the St. Maries hunting area. The witness estimated the sounds were hundreds of yards away.', { site: point(47.24378, -116.39764) }],
  84698: ['0f34571ad37a99', 'Explicit GPS matches the second Lake of the Woods incident only. No location is inferred for the earlier incident.', {
    site: point(39.503130, -120.391702), represents: 'Second Lake of the Woods incident only',
  }],
  84713: ['7c58ccfb74aecf', 'Reported along Singer Hill Road outside Johnstown. Retain only the approximate BFRO location.'],
  84780: ['26a1cd3a6f2eba', 'Point matches the November 2026 rock throwing at Big Slough. The February 2009 road crossing has a different coordinate, retained as context only.', {
    site: point(31.49927, -95.11012), represents: 'November 2026 rock throwing incident only',
    context: point(31.40476, -95.14295), role: 'other_incident_location',
  }],
  84800: ['2ff529f6e83bde', 'The follow-up and account identify 214th Avenue East north of Sumner-Buckley Highway. The boundary describes the approximate vicinity.'],
  84807: ['500865de479c26', 'Ivie Creek Rest Area near I-70. The published coordinate and KMZ agree on the rest area vicinity.', { site: point(38.75503, -111.41823) }],
  84812: ['22540019d9c3b7', 'Both the description and narrative identify the rest stop near Bedford on the drive from Thayne.'],
  84822: ['20797c411099c0', 'The title and meadow description identify Highway 75 north of Omaha. Nearest road says Highway 77. Retain the approximate BFRO point with county attribution as published.'],
  84826: ['555260eaa9abb4', 'The explicit location agrees with the KMZ in the Old Sugarlands Trail area.', { site: point(35.6809122, -83.5305917) }],
  84841: ['2971f5fcf0e246', 'Explicit coordinates match the High Falls State Park location. The sound source near or beyond the river was uncertain.', { site: point(33.16989, -84.00923) }],
  84843: ['207852bc3be58f', 'The Blue Trail GPS lies inside the Peachtree Rock preserve boundary. Keep its approximate center and boundary together.', { site: point(33.828, -81.202) }],
  84864: ['5eab5633211dbc', 'The published coordinate pair matches the KMZ vicinity between Gatlinburg and Pigeon Forge. Sounds came from the woods.', { site: point(35.76238, -83.51563) }],
  84876: ['088679c5404008', 'Investigator identifies the approximate location of the howl near Muncy, consistent with the KMZ.', { site: point(41.256555, -76.844331) }],
  84879: ['b076b88e991c82', 'No KMZ geometry. Explicit DMS pin is the parking location. Interview places the sounds about a mile farther on.', {
    hold: true, context: point(dms(41, 32, 26), -dms(71, 51, 27.3)), role: 'parking_location',
  }],
  84880: ['d280c5f9ef5aab', 'The investigator cannot locate this 1984 campsite along the Appalachian Trail. A lone KMZ point would imply an unsupported site.', { hold: true }],
  84884: ['f92cc1383ddf30', 'The explicit coordinates agree with the British Columbia placemark near Monte Lake. The source of the knocks was farther up the trail.', { site: point(50.590175, -119.740289) }],
}

function ringCheck(ring, marker, site, state) {
  if (!Array.isArray(ring) || ring.length < 4 || !ring.every(valid)) return { error: 'invalid_vertices' }
  if (ring[0].lat !== ring.at(-1).lat || ring[0].lng !== ring.at(-1).lng) return { error: 'open_ring' }
  const polygon = turf.polygon([ring.map(xy)])
  if (turf.area(polygon) < 1e-6 || turf.kinks(polygon).features.length) return { error: 'degenerate_or_self_crossing' }
  return {
    area_m2: Math.round(turf.area(polygon)), contains_kmz_point: valid(marker) && turf.booleanPointInPolygon(xy(marker), polygon),
    contains_reported_site: site ? turf.booleanPointInPolygon(xy(site), polygon) : null,
    within_published_state: state ? ring.every(v => turf.booleanPointInPolygon(xy(v), state.shape)) : null,
  }
}

function review(id) {
  const source = read(join(run, 'reports', id + '.json'))
  const { proposed, provenance, url } = source
  const kmz = fresh.get(id)
  const fingerprint = sha(JSON.stringify([id, proposed, kmz?.position, kmz?.boundary_rings]))
  const [expected, reason, rules = {}] = decisions[id] || []
  const row = { id, source_url: url, use_kmz_point: false, use_kmz_boundary: false, evidence_sha256: fingerprint }
  if (source.bfroReportId !== id || source.status !== 'parsed' || !expected || !fingerprint.startsWith(expected)) {
    return { ...row, review_required: true, reason: 'New or changed evidence requires a contextual location review.' }
  }
  if (sha(readFileSync(join(run, 'cache', provenance.snapshot))) !== provenance.sha256) throw Error('Report hash mismatch for ' + id)
  const fields = proposed.source_fields
  const state = states.find(s => s.name === fields.state)
  const province = fields.country === 'Canada' && provinces.find(p => p.name === fields.province)
  const code = state?.code || (province && province.name === 'British Columbia' ? 'CA-BC' : null)
  const places = listings.filter(l => l.report_ids.includes(id))
  const county = fields.county?.replace(/ County$/, '') || ''
  const listed = places.length > 0 && places.every(l => {
    const query = new URL(l.url).searchParams
    return query.get('state')?.toUpperCase() === code && (query.get('county') || '') === county
  })
  const inRegion = p => valid(p) && (state ? turf.booleanPointInPolygon(xy(p), state.shape) :
    province && province.rings.some(r => turf.booleanPointInPolygon(xy(p), turf.polygon([r]))))
  const p = kmz?.position
  const checks = (kmz?.boundary_rings || []).map(r => ringCheck(r, p, rules.site, state))
  const distances = [rules.site, rules.corroboration, rules.context].filter(Boolean).map(v => ({
    ...v, within_region: inRegion(v), kmz_distance_m: valid(p) ? Math.round(turf.distance(xy(p), xy(v), { units: 'meters' })) : null,
  }))
  const aligned = !kmz || (proposed.title.endsWith(kmz.title) && proposed.sightingClass === kmz.sightingClass &&
    (!county || kmz.description_text.includes(fields.county + 'Click')))
  const accepted = !!(listed && aligned && (!p || inRegion(p)) && (!rules.replacement || inRegion(rules.replacement)) &&
    distances.every(d => d.within_region))
  Object.assign(row, {
    reason: accepted ? reason : 'Administrative or source mismatch. Review the location before mapping.',
    review_required: !accepted, region_code: code, matched_listing: listed, listing_urls: places.map(l => l.url),
    placemark_matches_source: kmz ? aligned : null, kmz_in_region: p ? !!inRegion(p) : null,
    boundary_checks: checks, published_coordinates: distances,
  })
  if (!accepted) return row
  row.use_kmz_point = !!(p && !rules.hold)
  row.use_kmz_boundary = row.use_kmz_point && !rules.noBoundary && checks.length > 0 &&
    checks.every(c => !c.error && c.contains_kmz_point && c.contains_reported_site !== false && c.within_published_state === true)
  if (rules.represents) row.point_represents = rules.represents
  if (rules.context) row.context_coordinates = [{
    ...rules.context, role: rules.role, interpretation: reason, source_field: 'location_details', source_text: fields.location_details,
  }]
  if (rules.replacement) row.replacement_reported_site = {
    ...rules.replacement, role: 'source_reported_site', accuracy: 'unknown', verified_subject_position: false,
    source_field: 'location_details', source_text: fields.location_details,
  }
  return row
}

const reports = ids.map(review)
const totals = {
  reviewed: reports.length, kmz_points: reports.filter(r => r.use_kmz_point).length,
  replacement_sites: reports.filter(r => r.replacement_reported_site).length,
  boundaries: reports.filter(r => r.use_kmz_boundary).length,
  pending: reports.filter(r => r.review_required).map(r => r.id),
}
const result = {
  run: name, baseline: summary.baseline, changed_existing_geometry: changed, totals,
  scope: 'BFRO placemarks, report text and geographic listings checked against US state or generalized Canadian province polygons. County labels are cross-checked as text. Source accuracy is unknown.',
  reports,
}
writeFileSync(join(run, 'geometry-review.json'), JSON.stringify(result, null, 2) + '\n')
console.log(totals)
if (totals.pending.length) process.exitCode = 1
