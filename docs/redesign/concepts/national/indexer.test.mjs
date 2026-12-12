// Run with node --test docs/redesign/concepts/national/indexer.test.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { createIndex, MAX_ZOOM } from './indexer.mjs';

const world = [-180, -90, 180, 90];
const snapshot = new URL('./reports.json', import.meta.url);
const { reports } = JSON.parse(readFileSync(snapshot, 'utf8'));
const mapped = reports.filter(r => r.position);
const index = createIndex(reports);
const sum = items => items.reduce((total, item) => total + item.count, 0);

test('each mapped report appears exactly once at every zoom, including stacks', () => {
  assert.equal(index.mappedCount, 4403);
  assert.equal(index.locationCount, 4360);
  assert.equal(reports.length - index.mappedCount, 1138);
  for (let z = 0; z <= MAX_ZOOM; z++) {
    const items = index.query(world, z);
    assert.equal(new Set(items.map(item => item.key)).size, items.length);
    assert.equal(sum(items), mapped.length);
    const remaining = new Set(mapped);
    for (const item of items) {
      const rows = index.members(item);
      assert.equal(rows.length, item.count);
      for (const report of rows) assert.ok(remaining.delete(report), 'missing or duplicated original report');
    }
    assert.equal(remaining.size, 0);
  }
});

test('a cluster expands to the first meaningful split and preserves all members', () => {
  const levels = Array.from({ length: MAX_ZOOM + 1 }, (_, z) =>
    new Map(index.query(world, z).map(item => [item.key, item])));
  for (const [zoom, items] of levels.entries()) {
    for (const item of items.values()) {
      if (item.kind !== 'cluster') continue;
      const split = index.expansion(item);
      assert.ok(split > zoom && split <= MAX_ZOOM + 1);
      const children = index.children(item);
      assert.ok(children.length > 1);
      assert.equal(sum(children), item.count);
      assert.ok(levels[split - 1].has(item.key));
      if (split <= MAX_ZOOM) {
        assert.ok(!levels[split].has(item.key));
        for (const child of children) assert.ok(levels[split].has(child.key));
      }
    }
  }
});

test('clusters are unchanged when list sorting changes input order', () => {
  const reordered = createIndex(reports.slice().reverse());
  for (const zoom of [4, 7, 10]) {
    const clusters = idx => idx.query(world, zoom).filter(item => item.kind === 'cluster');
    assert.deepEqual(clusters(reordered), clusters(index));
  }
});

test('shared and nearly overlapping locations stay selectable at the zoom limit', () => {
  const items = index.query(world, MAX_ZOOM);
  const stacks = items.filter(item => item.kind === 'stack');
  assert.equal(stacks.length, 38);
  assert.equal(sum(stacks), 81);
  const thurston = index.query([-122.42, 46.8, -122.4, 46.81], MAX_ZOOM);
  assert.equal(thurston.length, 1);
  assert.equal(thurston[0].kind, 'stack');
  assert.deepEqual(index.members(thurston[0]).map(r => r.id).sort(), [1680, 1681, 1682]);
  assert.equal(index.expansion(thurston[0]), null);
  assert.deepEqual(index.children(thurston[0]), []);
  const tight = items.filter(item => item.kind === 'cluster');
  assert.ok(tight.length > 0);
  for (const item of tight) assert.equal(index.expansion(item), MAX_ZOOM + 1);
  assert.deepEqual(index.query(world, MAX_ZOOM + 1), items);
});

test('filtering to an empty, invalid, list-only or single result is safe', () => {
  const invalid = [{}, { position: { lng: 10, lat: null } }, { position: { lat: 0, lng: 190 } }];
  assert.deepEqual(createIndex([]).query(world, 0), []);
  assert.deepEqual(createIndex(invalid.concat(reports.filter(r => !r.position))).query(world, 4), []);
  const one = createIndex([mapped[0]]);
  const [single] = one.query(world, 4.6);
  assert.equal(single.kind, 'single');
  assert.equal(single.id, mapped[0].id);
  assert.deepEqual(one.members(single), [mapped[0]]);
  assert.equal(one.expansion(single), null);
});

test('report timings for the local snapshot, excluding rendering and network', t => {
  const timings = [];
  for (let i = 0; i < 10; i++) {
    const start = performance.now();
    createIndex(reports);
    timings.push(performance.now() - start);
  }
  timings.sort((a, b) => a - b);
  t.diagnostic('Median build (ms) ' + ((timings[4] + timings[5]) / 2).toFixed(2));
  for (const [label, bounds, zoom] of [
    ['World', world, 4],
    ['Washington', [-125, 45, -116, 50], 7],
    ['Olympic Peninsula', [-125, 46.7, -122, 48.6], 9]
  ]) {
    const n = 1000;
    const start = performance.now();
    let total = 0;
    for (let i = 0; i < n; i++) total += index.query(bounds, zoom).length;
    const mean = (performance.now() - start) / n;
    t.diagnostic([label, 'zoom', zoom, 'markers', total / n, 'mean query (ms)', mean.toFixed(4)].join(' '));
  }
});
