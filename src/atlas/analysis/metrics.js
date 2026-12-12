import mentionIds from './mentions.js'

const months = 'January February March April May June July August September October November December'.split(' ')
const seasons = ['Winter', 'Spring', 'Summer', 'Fall']
const sets = Object.fromEntries(Object.entries(mentionIds).map(([axis, groups]) => [
  axis, Object.fromEntries(Object.entries(groups).map(([label, ids]) => [label, new Set(ids)])),
]))

export const missing = {
  Month: 'No month',
  Season: 'No season',
  Decade: 'No single year',
  Time: 'No time tag',
  Environment: 'No terrain tag',
}

const firstDecade = 1940
export function buckets(axis, reports) {
  if (sets[axis]) return Object.keys(sets[axis])
  if (axis === 'Month') return months
  if (axis === 'Season') return seasons
  const end = reports.reduce((max, report) => Math.max(max, report.year || 0), 2020)
  const labels = [`Before ${firstDecade}`]
  for (let year = firstDecade; year <= end; year += 10) labels.push(`${year}s`)
  return labels
}

function labelsFor(report, axis) {
  if (sets[axis]) {
    return Object.keys(sets[axis]).filter(label => sets[axis][label].has(report.id))
  }
  if (axis === 'Month') return months[report.month - 1] ? [months[report.month - 1]] : []
  if (axis === 'Season') return seasons.includes(report.season) ? [report.season] : []
  if (axis === 'Decade' && Number.isInteger(report.year)) {
    return [report.year < firstDecade ? `Before ${firstDecade}` : `${Math.floor(report.year / 10) * 10}s`]
  }
  return []
}

export function matchesBucket(report, axis, bucket) {
  if (!bucket) return true
  const labels = labelsFor(report, axis)
  return bucket === missing[axis] ? !labels.length : labels.includes(bucket)
}

export function distribution(reports, axis) {
  const labels = buckets(axis, reports)
  const counts = new Map(labels.map(label => [label, 0]))
  let unknown = 0
  for (const report of reports) {
    const values = labelsFor(report, axis)
    if (!values.length) unknown++
    for (const label of values) counts.set(label, counts.get(label) + 1)
  }
  const bars = labels.map(label => ({ label, count: counts.get(label) }))
  return { bars, unknown, max: Math.max(1, ...counts.values()) }
}

// A comparison's base is the filtered set before selection. Count every report,
// including list-only reports. Regions with no selected reports stay visible.
export function compareRegions(reports, matches) {
  const ids = new Set(matches.map(report => report.id))
  const groups = new Map()
  for (const report of reports) {
    const region = report.state || report.region || 'Unspecified'
    const row = groups.get(region) || { region, total: 0, count: 0, mapped: 0 }
    row.total++
    if (ids.has(report.id)) {
      row.count++
      if (report.position) row.mapped++
    }
    groups.set(region, row)
  }
  return [...groups.values()].sort((a, b) => b.count - a.count || b.total - a.total || a.region.localeCompare(b.region))
}

// Keep the early period visible without devoting most of the chart to empty years.
// The first bin has explicit bounds. Every subsequent bin is exactly one year.
export function yearHistogram(reports, range) {
  const counts = new Map()
  // Retain the reviewed snapshot's extent even when a filter removes its endpoints.
  let oldest = Math.min(1811, range?.[0] ?? Infinity)
  let newest = Math.max(2026, range?.[1] ?? 0)
  let unknown = 0
  for (const { year } of reports) {
    if (!Number.isInteger(year)) { unknown++; continue }
    const key = Math.max(firstDecade - 1, year)
    counts.set(key, (counts.get(key) || 0) + 1)
    oldest = Math.min(oldest, year)
    newest = Math.max(newest, year)
  }
  const bars = []
  for (let year = firstDecade - 1; year <= newest; year++) {
    bars.push({ start: year < firstDecade ? oldest : year, end: year, count: counts.get(year) || 0 })
  }
  return { bars, unknown, max: Math.max(1, ...counts.values()) }
}

export function brushBounds(bars, start, end) {
  return [bars[Math.min(start, end)].start, bars[Math.max(start, end)].end]
}

function safeField(value) {
  if (Number.isFinite(value)) return String(value)
  const text = String(value ?? '').replace(/\s+/g, ' ').trim()
  // Quote as CSV, then prevent spreadsheet formula interpretation of text cells.
  const prefix = /^[=+\-@＝＋－＠]/.test(text) ? "'" : ''
  return `"${prefix}${text.replaceAll('"', '""')}"`
}

export function reportsCSV(reports) {
  const header = ['bfro_id', 'title', 'class', 'region', 'county', 'encounter_date', 'date_precision', 'season',
    'latitude', 'longitude', 'location_status', 'time_mentions', 'environment_mentions', 'source_url']
  const rows = reports.map(report => [
    report.id, report.sourceTitle ?? report.title, report.cls, report.state, report.county,
    report.reported_date?.value ?? (report.reported_date ? '' : report.date),
    report.reported_date?.precision, report.season,
    report.position?.lat, report.position?.lng, report.map_status || (report.position ? 'approximate_location' : 'no_usable_location'),
    labelsFor(report, 'Time').join(' | '), labelsFor(report, 'Environment').join(' | '), report.url,
  ])
  return [header, ...rows].map(row => row.map(safeField).join(',')).join('\r\n') + '\r\n'
}
