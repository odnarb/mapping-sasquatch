import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { createIndex, MAX_ZOOM } from './indexer.mjs'
import { between, centerOn, frame, screen } from './projection.mjs'

const snapshot = new URL('../../../public/bfro-reviewed/index.json', import.meta.url)
const { reports } = JSON.parse(readFileSync(snapshot, 'utf8'))
const mapped = reports.filter(r => r.position)
const index = createIndex(reports)
const globe = [-180, -90, 180, 90]
const sum = items => items.reduce((n, item) => n + item.count, 0)

test('all mapped reports, including stacks, appear once at every zoom', () => {
  const places = new Set(mapped.map(r => r.position.lat + ',' + r.position.lng))
  assert.equal(index.mappedCount, mapped.length)
  assert.equal(index.locationCount, places.size)
  for (let z = 0; z <= MAX_ZOOM; z++) {
    const items = index.query(globe, z)
    assert.equal(new Set(items.map(p => p.key)).size, items.length)
    assert.equal(sum(items), mapped.length)
    const expected = new Set(mapped)
    for (const item of items) {
      const members = index.members(item)
      assert.equal(members.length, item.count)
      for (const report of members) assert.ok(expected.delete(report))
    }
    assert.equal(expected.size, 0)
  }
})

test('cluster selection jumps to its first split and conserves each group’s count', () => {
  const levels = Array.from({ length: MAX_ZOOM + 1 }, (_, z) =>
    new Map(index.query(globe, z).map(p => [p.key, p])))
  for (const [z, level] of levels.entries()) {
    for (const item of level.values()) {
      if (item.kind !== 'cluster') continue
      const split = index.expansion(item)
      const children = index.children(item)
      assert.ok(split > z && split <= MAX_ZOOM + 1)
      assert.ok(children.length > 1)
      assert.equal(sum(children), item.count)
      assert.equal(levels[split - 1].get(item.key), item)
      if (split <= MAX_ZOOM) {
        assert.ok(!levels[split].has(item.key))
        for (const child of children) assert.equal(levels[split].get(child.key), child)
      }
    }
  }
})

test('shared coordinates and close pairs remain accessible after zooming', () => {
  const here = { lat: 46.803, lng: -122.4133 }
  const shared = [1, 2, 3].map(id => ({ id, position: here }))
  const exact = createIndex(shared)
  const [stack] = exact.query(globe, MAX_ZOOM)
  assert.equal(stack.kind, 'stack')
  assert.equal(exact.expansion(stack), null)
  assert.deepEqual(exact.members(stack), shared)
  const near = createIndex([...shared, { id: 4, position: { ...here, lat: 46.80301 } }])
  const [tight] = near.query(globe, MAX_ZOOM)
  assert.equal(tight.kind, 'cluster')
  assert.equal(near.expansion(tight), MAX_ZOOM + 1)
  assert.equal(near.members(tight).length, 4)
})

test('empty filters, missing locations and nonnumeric coordinates do not fabricate points', () => {
  const bad = [{}, { position: null }, { position: { lng: 0, lat: null } }, { position: { lat: 0, lng: 190 } }]
  assert.deepEqual(createIndex([]).query(globe, 0), [])
  assert.deepEqual(createIndex(bad).query(globe, 4), [])
  const only = createIndex([mapped[0]])
  const [pin] = only.query(globe, 4.2)
  assert.equal(pin.kind, 'single')
  assert.equal(pin.id, mapped[0].id)
  assert.equal(only.members(pin)[0], mapped[0])
})

test('the camera fits the archive and puts selections between controls and timeline', () => {
  const points = mapped.map(r => r.position)
  for (const view of [
    { width: 320, height: 560, top: 117, bottom: 85 },
    { width: 1024, height: 816, top: 80, bottom: 144 },
  ]) {
    const camera = frame(points, view)
    const projection = screen(view, camera)
    for (const point of points) {
      const [x, y] = projection.point(point)
      assert.ok(x >= 0 && x <= view.width && y >= 0 && y <= view.height)
    }
    const target = centerOn(points[0], 12, view)
    const [x, y] = screen(view, between(camera, target, 1)).point(points[0])
    assert.ok(Math.abs(x - view.width / 2) < 0.01)
    assert.ok(Math.abs(y - (view.height + view.top - view.bottom) / 2) < 0.01)
  }
})
