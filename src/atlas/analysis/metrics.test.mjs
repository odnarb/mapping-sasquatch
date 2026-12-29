// node --test src/atlas/analysis/metrics.test.mjs
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { prepareIndex, withinRange } from '../model.js'
import { brushBounds, compareRegions, distribution, matchesBucket, missing, reportsCSV, yearHistogram } from './metrics.js'
import { findMentions } from './terms.js'

const dataset = new URL('../../../public/bfro-reviewed/index.json', import.meta.url)
const { all, byId } = prepareIndex(JSON.parse(readFileSync(dataset, 'utf8')))
const sum = bars => bars.reduce((total, bar) => total + bar.count, 0)

test('all chart values, including unknowns, open the matching records', () => {
  for (const [axis, absent] of Object.entries(missing)) {
    const { bars, unknown } = distribution(all, axis)
    for (const { label, count } of [...bars, { label: absent, count: unknown }]) {
      assert.equal(all.filter(report => matchesBucket(report, axis, label)).length, count)
    }
    assert.ok(all.every(report => matchesBucket(report, axis, '')))
    if (['Month', 'Season', 'Decade'].includes(axis)) assert.equal(sum(bars) + unknown, all.length)
  }
})

test('regional calendar charts use a reviewed encounter date and the independent source season', () => {
  const peninsula = all.filter(r => r.region === 'WA' &&
    ['Clallam County', 'Jefferson County', 'Mason County', 'Grays Harbor County'].includes(r.county))
  const july = peninsula.filter(r => matchesBucket(r, 'Month', 'July'))
  assert.equal(peninsula.length, 103)
  assert.equal(july.length, 15)
  assert.equal(july.filter(r => r.position).length, 13)
  assert.equal(distribution(peninsula, 'Season').unknown, 2)
  assert.equal(distribution(peninsula, 'Month').unknown, 13)
  assert.equal(distribution(peninsula, 'Decade').unknown, 6)
  assert.equal(matchesBucket(byId.get(1681), 'Month', 'No month'), true)
  assert.equal(matchesBucket(byId.get(1681), 'Season', 'Fall'), true)
})

test('literal tags support overlapping terms without double counting or inferring from clock times', () => {
  const example = { environment: 'Wooded mountains, on a road near the river, another road and ponds.',
    time_and_conditions: '11:25 PM, light rain.' }
  assert.deepEqual(findMentions(example, 'Environment'), ['Woods', 'Water', 'Hills', 'Roads'])
  assert.deepEqual(findMentions(example, 'Time'), [])
  assert.deepEqual(findMentions({ time_and_conditions: 'Midnight and dawn the next morning' }, 'Time'),
    ['Dawn', 'Morning', 'Night'])
  assert.deepEqual(findMentions({ environment: 'driver, roadway, woodstock, cornfield' }, 'Environment'), [])
  assert.deepEqual(findMentions({ environment: 'Pond\nAbout BFRO Investigator M: Lives near the woods.' }, 'Environment'), ['Water'])
  assert.equal(matchesBucket(byId.get(65667), 'Environment', 'Water'), true)
  assert.equal(matchesBucket(byId.get(65667), 'Environment', 'Woods'), true)
  assert.equal(matchesBucket(byId.get(65667), 'Time', 'Evening'), true)
  assert.equal(matchesBucket(byId.get(26767), 'Time', 'No time tag'), true)
})

test('year brush is inclusive, reversible and retains unknowns only when cleared', () => {
  const { bars, unknown } = yearHistogram(all)
  assert.deepEqual(bars[0], { start: 1811, end: 1939, count: 18 })
  assert.equal(unknown, 654)
  assert.equal(sum(bars) + unknown, all.length)
  assert.deepEqual(brushBounds(bars, 2, 0), [1811, 1941])
  assert.deepEqual(brushBounds(bars, 0, 2), [1811, 1941])
  assert.deepEqual(brushBounds(bars, 1, 1), [1940, 1940])
  const start = bars.findIndex(b => b.start === 2000)
  assert.equal(withinRange(all, brushBounds(bars, start, start + 9)).length, 1593)
  assert.equal(withinRange(all, [1811, 2026]).length, all.length - unknown)
  assert.equal(withinRange(all, null).length, all.length)
  assert.equal(yearHistogram([]).max, 1)
})

test('regional comparison keeps base denominators, empty regions and list-only reports', () => {
  const reports = [byId.get(1680), byId.get(47855), byId.get(147)]
  assert.deepEqual(compareRegions(reports, [byId.get(47855)]), [
    { region: 'Washington', total: 2, count: 1, mapped: 0 },
    { region: 'California', total: 1, count: 0, mapped: 0 },
  ])
})

test('CSV escapes quotes, formulas, embedded line breaks and preserves numeric longitudes', () => {
  const rows = [
    { ...byId.get(1681), sourceTitle: ' \r\n =formula("payload")', county: '@query', state: '+test' },
    { ...byId.get(47855), sourceTitle: 'an account, printed\non two lines' },
  ]
  const [header, first, second, last] = reportsCSV(rows).split('\r\n')
  assert.match(header, /encounter_date/)
  assert.ok(first.includes(`"'=formula(""payload"")"`))
  assert.ok(first.includes(`"'+test","'@query"`))
  assert.ok(first.includes(',"1981","year",'))
  assert.ok(first.includes(',46.803,-122.4133,'))
  assert.ok(second.includes('"an account, printed on two lines"'))
  assert.ok(second.includes(',"","","no_usable_location"'))
  assert.equal(last, '')
})
