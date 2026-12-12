// Offline only. The public build gets finding aids, never the books or narratives.
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'
import { prepareCatalog, readLocalBook, searchCatalog } from '../src/atlas/library/catalog.js'

const root = fileURLToPath(new URL('../', import.meta.url))
const bytes = file => readFileSync(join(root, file))
const read = file => JSON.parse(bytes(file))
const hash = file => createHash('sha256').update(bytes(file)).digest('hex')
const path = 'data/Bobbie-Short-accounts-reviewed.json'
const manifest = read('data/analysis/bobbie-short-rebuild/manifest.json')
const { counts } = manifest
assert.equal(manifest.catalog_path, path)
assert.equal(hash(path), manifest.catalog_sha256)
assert.equal(counts.unclassified_units, 0)
assert.equal(manifest.validation.source_coverage_complete, true)
const catalog = read(path)
assert.equal(catalog.dataset_id, 'bobbie-short-reviewed-accounts')
assert.equal(catalog.built_at, manifest.built_at)
assert.deepEqual(catalog.source_documents, manifest.source_documents)
const documents = new Map(catalog.source_documents.map(doc => [doc.part, doc]))
const groups = new Map()
const ids = new Set(catalog.accounts.map(a => a.id))
assert.equal(ids.size, counts.source_accounts)
assert.equal(ids.size, 1006)
assert.equal(catalog.accounts.length, ids.size)
assert.equal(catalog.source_documents.reduce((sum, doc) => sum + doc.pages, 0), counts.source_pages)
for (const row of catalog.accounts) {
  const doc = documents.get(row.source.part)
  assert.equal(doc.sha256, row.source.pdf_sha256)
  const pages = row.source.physical_pages
  assert.ok(pages.length && pages.every((n, i) => Number.isInteger(n) && n > 0 && n <= doc.pages && n === pages[0] + i))
  assert.ok(row.narrative.trim() && row.title.trim() && row.account_group_id)
  if (!groups.has(row.account_group_id)) groups.set(row.account_group_id, [])
  groups.get(row.account_group_id).push(row.id)
  for (const relation of row.related_accounts) assert.ok(ids.has(relation.id))
}
assert.equal(groups.size, counts.account_groups)
assert.equal([...groups.values()].filter(g => g.length > 1).length, counts.groups_with_known_retellings)
const accounts = catalog.accounts.map(row => {
  const { id, title, account_type, incident_scope, source, location, event_date, related_accounts } = row
  const { text, year, year_end, precision, qualifier } = event_date
  const { country, state_province, county, locality } = location
  return {
    id, title, type: account_type, scope: incident_scope, part: Number(source.part.slice(-1)),
    pages: source.physical_pages, transcribed: source.fragments.some(f => f.method === 'manual_image_transcription'),
    date: { text, year, year_end, precision, qualifier },
    place: location.text, regions: [locality, county, state_province, country].filter(Boolean),
    retellings: groups.get(row.account_group_id).filter(other => other !== id),
    // Some pairs have two review notes describing the same relationship.
    related: related_accounts.filter((r, i) => r.relationship !== 'same_account_retelling' &&
      related_accounts.findIndex(a => a.id === r.id && r.relationship === a.relationship) === i)
      .map(({ id, relationship }) => ({ id, relationship })),
  }
})
assert.equal(accounts.filter(a => a.place).length, counts.accounts_with_named_location)
assert.equal(accounts.filter(a => a.date.year != null).length, counts.accounts_with_event_year)
for (const [type, total] of Object.entries(counts.by_account_type)) {
  assert.equal(accounts.filter(a => a.type === type).length, total)
}
const metadata = {
  total: accounts.length, source_snapshot: catalog.built_at.slice(0, 10), built_at: catalog.built_at,
  source_pages: counts.source_pages, with_year: counts.accounts_with_event_year,
  with_location: counts.accounts_with_named_location, retelling_groups: counts.groups_with_known_retellings,
  catalog_sha256: manifest.catalog_sha256,
}
const index = { metadata, accounts }
const file = 'public/bobbie-short/index.json'
const book = await readLocalBook(index, new Blob([bytes(path)]))
await assert.rejects(readLocalBook(index, new Blob(['{}'])), /Different catalog revision/)
const local = prepareCatalog(index, book)
assert.ok(accounts.every(a => new Set([...a.retellings, ...a.related.map(r => r.id)]).size === a.retellings.length + a.related.length))
assert.ok(searchCatalog(local, { query: 'sleepy cat', part: '2' }).some(a => a.id === 'bs-p2-0169-004-00000'))
assert.equal(searchCatalog(local, { type: 'fictional_example' })[0].date.year, null)
assert.equal(searchCatalog(local, { facet: 'year' }).length, metadata.with_year)
assert.equal(searchCatalog(local, { facet: 'place' }).length, metadata.with_location)
assert.equal(searchCatalog(local, { facet: 'linked' }).length, 70)
assert.equal(searchCatalog(local, { part: '1' }).length, counts.by_part.part1)
assert.equal(searchCatalog(local, { query: 'bs-p1-0011-005-00000' })[0].date.text, 'September 1985')
assert.ok(!JSON.stringify(index).includes('"narrative"'))
if (!process.argv.includes('--check')) {
  mkdirSync(join(root, dirname(file)), { recursive: true })
  writeFileSync(join(root, file), JSON.stringify(index))
}
assert.deepEqual(read(file), index)
console.log('Verified Bobbie Short browser catalog', metadata)
