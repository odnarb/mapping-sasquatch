const months = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(' ')
export const defaults = {
  search: '', region: '', county: '', classes: [], seasons: [], points: '', savedOnly: false,
}
export const peninsula = 'Olympic Peninsula'
const counties = new Set(['Clallam County', 'Jefferson County', 'Grays Harbor County', 'Mason County'])

export const countLabel = count => count.toLocaleString('en-US')
export const reportCount = count => countLabel(count) + (count === 1 ? ' report' : ' reports')

// The reviewed date is a calendar value, with variable precision. Never promote
// free text (including ranges and multiple incidents) to a single observation.
export function prepareReport(row, names) {
  const { value, precision } = row.reported_date || {}
  const [year, month, day] = value?.split('-').map(Number) || []
  const date = month ? `${months[month - 1]}${day ? ' ' + day + ',' : ''} ${year}`
    : year ? String(year) : precision === 'multiple_incidents' ? 'Multiple dates' : 'Year unclear'
  const sourceTitle = row.title.replace(/^BFRO Report #?\d+:\s*/i, '') || `Report #${row.id}`
  // Relative publication labels can be years out of date. Preserve the source
  // headline in the transcript citation and export.
  const title = sourceTitle.replace(/^(YESTERDAY|RECENT|TWO DAYS AGO)\b\s*(?:\([^)]*\))?[:!\s]+/, '')
    // The malformed date refers to a different Beach Pond report.
    .replace(/ of Beach Pond sighting on July 5, 20206$/, ' of Beach Pond') || sourceTitle
  const state = names.get(row.region) || row.region
  const terms = [sourceTitle, row.county, state, row.region, row.nearest_town, row.id].join(' ').toLowerCase()
  return {
    ...row, sourceTitle, title, state, terms, date, year: year || null, month: month || null,
    season: row.raw_date_fields?.season || 'Unknown', cls: row.classification.slice(-1),
    url: row.status === 'archived' ? '' : row.source_url,
  }
}

export function prepareIndex({ metadata, reports }) {
  const names = new Map(metadata.regions.map(({ code, label }) => [code, label]))
  const all = reports.map(row => prepareReport(row, names))
  return { all, metadata, names, byId: new Map(all.map(r => [r.id, r])) }
}

// The index is required. Individual transcripts are optional on static hosts,
// which may serve the app's HTML shell in place of a missing JSON file.
export async function readArchiveFile(response, reportId) {
  if (reportId != null && response.status === 404) return null
  if (!response.ok) throw new Error(`Archive request failed (${response.status})`)
  if (reportId == null) return prepareIndex(await response.json())
  const body = await response.text()
  if (/^\s*<(?:!doctype\s+html|html)\b/i.test(body)) return null
  const report = JSON.parse(body)
  if (report?.id !== reportId) throw new Error('Unexpected report ID')
  return report
}

export function filterIndex(all, filters, saved) {
  const { search, region, county, seasons, classes, points, savedOnly } = filters
  const terms = search.trim().toLowerCase().split(/\s+/).filter(Boolean)
  return all.filter(r =>
    (!region || r.region === region) &&
    (!county || (county === peninsula ? r.region === 'WA' && counties.has(r.county) : r.county === county)) &&
    (!classes.length || classes.includes(r.cls)) && (!seasons.length || seasons.includes(r.season)) &&
    (!points || (points === 'mapped') === Boolean(r.position)) &&
    (!savedOnly || saved.has(r.id)) &&
    terms.every(t => /^#?\d+$/.test(t) ? r.id === Number(t.replace('#', '')) : r.terms.includes(t)))
}

export function withinRange(all, range) {
  return range ? all.filter(r => r.year >= range[0] && r.year <= range[1] && r.year !== null) : all
}

export function sortRows(rows, order) {
  const direction = order === 'Oldest' ? 1 : -1
  return [...rows].sort((a, b) => {
    if (order === 'Report #') return a.id - b.id
    if (order === 'Region') return a.state.localeCompare(b.state) || a.id - b.id
    const x = a.reported_date?.value || ''
    const y = b.reported_date?.value || ''
    if (!x || !y) return Number(!x) - Number(!y) || b.id - a.id
    return direction * x.localeCompare(y) || b.id - a.id
  })
}
