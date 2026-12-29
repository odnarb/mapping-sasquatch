import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { defaults, filterIndex, peninsula, prepareIndex, readArchiveFile, sortRows, withinRange } from './model.js'
import { matchesBucket } from './analysis/metrics.js'

const archive = JSON.parse(readFileSync(new URL('../../public/bfro-reviewed/index.json', import.meta.url)))
const { all, byId } = prepareIndex(archive)
const filter = (patch, saved) => filterIndex(all, { ...defaults, ...patch }, saved)

test('static hosts can omit transcripts without hiding missing or broken indexes', async () => {
  const shell = () => new Response('  <!doctype html><html lang="en">', { headers: { 'Content-Type': 'text/html' } })
  const missing = () => new Response(null, { status: 404 })
  assert.equal(await readArchiveFile(missing(), 57781), null)
  assert.equal(await readArchiveFile(shell(), 57781), null)
  await assert.rejects(readArchiveFile(missing()))
  await assert.rejects(readArchiveFile(shell()))
  const first = archive.reports[0]
  const index = await readArchiveFile(Response.json({ metadata: archive.metadata, reports: [first] }))
  assert.deepEqual(index.byId.get(first.id), byId.get(first.id))
})

test('transcripts retain the matching account and distinguish failures from optional files', async () => {
  const report = { id: 57781, observed: 'Observation', follow_up: 'Follow-up' }
  assert.deepEqual(await readArchiveFile(Response.json(report), report.id), report)
  await assert.rejects(readArchiveFile(Response.json(report), 60))
  await assert.rejects(readArchiveFile(new Response('{'), report.id))
  await assert.rejects(readArchiveFile(new Response('<html>', { status: 503 }), report.id))
  await assert.rejects(readArchiveFile(new Response(null, { status: 403 }), report.id))
})

test('the index keeps list-only, archived and unresolved records', () => {
  assert.equal(all.length, archive.metadata.total)
  assert.equal(filter({ points: 'mapped' }).length, archive.metadata.with_points)
  assert.equal(filter({ points: 'unmapped' }).length, all.length - archive.metadata.with_points)
  assert.equal(byId.get(26767).url, '')
  assert.equal(byId.get(60).year, null)
  assert.equal(byId.get(60).month, null)
  assert.equal(byId.get(60).date, 'Year unclear')
  assert.equal(byId.get(57781).date, 'Feb 25, 2016')
  assert.equal(byId.get(57781).state, 'Washington')
  assert.ok(!byId.get(57781).title.startsWith('BFRO Report'))
  assert.equal(byId.get(84879).date, 'Dec 7, 2026')
  assert.match(byId.get(84879).sourceTitle, /20206$/)
  assert.doesNotMatch(byId.get(84879).title, /20206/)
  assert.doesNotMatch(byId.get(84780).title, /TWO DAYS AGO/)
})

test('search combines region names, county, town, title and exact ID', () => {
  const region = filter({ region: 'WA', county: peninsula })
  assert.equal(region.length, 103)
  assert.equal(region.filter(r => r.position).length, 93)
  assert.deepEqual(filter({ search: '#60' }).map(r => r.id), [60])
  assert.deepEqual(filter({ search: 'Hoh Jefferson washington Bogachiel 57781' }).map(r => r.id), [57781])
  assert.deepEqual(filter({ region: 'OR', search: '57781' }), [])
  assert.deepEqual(filter({ savedOnly: true, classes: ['A'], seasons: ['Winter'], region: 'WA' }, new Set([57781, 60]))
    .map(r => r.id), [57781])
})

test('the time brush and the analysis selection commute and retain the same records', () => {
  const chosen = r => matchesBucket(r, 'Month', 'February')
  const range = [2016, 2016]
  assert.deepEqual(withinRange(all, range).filter(chosen), withinRange(all.filter(chosen), range))
  assert.ok(withinRange(all, range).filter(chosen).includes(byId.get(57781)))
  assert.ok(withinRange(all, range).every(r => r.year === 2016))
  assert.equal(withinRange(all, null), all)
})

test('ordering keeps dates of unknown precision last without changing the map input', () => {
  const initial = [...all]
  for (const order of ['Oldest', 'Newest']) {
    const sorted = sortRows(all, order)
    assert.ok(sorted[0].year)
    assert.equal(sorted.at(-1).year, null)
    assert.deepEqual(all, initial)
  }
})
