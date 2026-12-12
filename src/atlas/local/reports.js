// Local reports never enter the source archives, bookmarks or spatial index.
import { answersFor, fields, fileSources, groups, observations, options } from './questions.js'

const dataset = 'mapping-sasquatch.local-reports'
export const storageKey = dataset + '.v1'

const optionalText = value => value === undefined || typeof value === 'string'
const validList = (values, choices) => Array.isArray(values) && new Set(values).size === values.length
  && values.every(v => choices.includes(v))
const validChoice = (value, choices) => value === undefined || value === '' || choices.includes(value)
const extraKeys = Object.values(groups).flatMap(group => group.extra ? [group.extra.key] : [])

function validAnswers(row) {
  if (row.details === undefined) return row.schemaVersion !== 2 // Original text-only entries
  if (!row.details || typeof row.details !== 'object' || Array.isArray(row.details)) return false
  if (row.schemaVersion === 2 && Object.keys(row.details).length !== row.observations.length) return false
  return Object.entries(row.details).every(([key, value]) => {
    if (!row.observations.includes(key) || !value) return false
    const { tags, extra } = groups[key]
    return validList(value.tags, tags) && validList(value.timing, options.timing)
      && (value.timing.length < 2 || !value.timing.includes('Unsure'))
      && optionalText(value.notes) && optionalText(value.message) && optionalText(value.sensation)
      && extraKeys.every(k => value[k] === undefined ||
        (extra?.key === k && validChoice(value[k], extra.choices)))
  })
}

function validFile(item, ids) {
  if (typeof item?.id !== 'string' || !/^[a-f0-9]{32}$/.test(item.id) || ids.has(item.id)) return false
  ids.add(item.id)
  return typeof item.name === 'string' && typeof item.type === 'string' && typeof item.caption === 'string'
    && Number.isSafeInteger(item.size) && item.size >= 0 && Number.isFinite(item.lastModified)
    && validChoice(item.source, fileSources) && validChoice(item.timing, options.timing)
}

export function parseReports(raw) {
  const reports = JSON.parse(raw)
  const ids = new Set()
  const files = new Set()
  if (!Array.isArray(reports) || !reports.every(report => {
    if (!report?.id || typeof report.id !== 'string' || ids.has(report.id)) return false
    // Don't silently downgrade records written by a newer version of the app.
    if (![undefined, 1, 2].includes(report.schemaVersion)) return false
    ids.add(report.id)
    return ['location', 'when', 'account', 'createdAt', 'updatedAt'].every(key => typeof report[key] === 'string')
      && report.account.trim() && Number.isFinite(Date.parse(report.createdAt)) && Number.isFinite(Date.parse(report.updatedAt))
      && validList(report.observations, observations) && validAnswers(report)
      && validChoice(report.perspective, options.perspective) && validChoice(report.lighting, options.lighting)
      && (report.schemaVersion !== 2 || Array.isArray(report.attachments))
      && Object.keys(fields).every(k => k === 'surroundings'
        ? report[k] === undefined || validList(report[k], options.surroundings) : optionalText(report[k]))
      && (report.attachments === undefined || (Array.isArray(report.attachments)
        && report.attachments.every(item => validFile(item, files))))
  })) throw Error('Invalid local reports')
  return reports
}

function newId() {
  // The app is also used over LAN HTTP, where randomUUID can be unavailable.
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), b => b.toString(16).padStart(2, '0')).join('')
}

export function prepareReport(draft, previous = null) {
  const now = new Date().toISOString()
  const selected = observations.filter(type => draft.observations.includes(type))
  const record = {
    id: previous?.id ?? newId(),
    createdAt: previous?.createdAt ?? now,
    updatedAt: now,
    schemaVersion: 2,
    observations: selected,
    details: Object.fromEntries(selected.map(key => [key, answersFor(draft, key)])),
    attachments: draft.attachments ?? [],
  }
  for (const key of Object.keys(fields)) {
    record[key] = key === 'surroundings' ? draft[key] ?? [] : (draft[key] ?? '').trim()
  }
  if (!record.account) throw Error('An account is required')
  return record
}

export class ReportChanged extends Error {}

export function writeReport(storage, previous, replacement) {
  if (!previous && !replacement) throw Error('Select a report to delete')
  // Re-read before every write so an older tab cannot silently undo edits.
  const reports = parseReports(storage.getItem(storageKey) ?? '[]')
  if (previous) {
    const index = reports.findIndex(r => r.id === previous.id)
    if (index === -1 || JSON.stringify(reports[index]) !== JSON.stringify(previous)) {
      throw new ReportChanged('This report changed in another tab. Open the latest copy before editing it.')
    }
    reports.splice(index, 1)
  }
  if (replacement) reports.unshift(replacement)
  const encoded = JSON.stringify(reports)
  parseReports(encoded)
  storage.setItem(storageKey, encoded)
}

export function exportReports(reports) {
  return JSON.stringify({ dataset, version: 1, exportedAt: new Date().toISOString(), reports }, null, 2)
}
