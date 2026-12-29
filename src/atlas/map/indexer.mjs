import Supercluster from 'supercluster';

export const MAX_ZOOM = 18;

/**
 * Build once per set of matching reports. Keep list-only results outside the
 * map. Exact matches share an anchor through every level, including the last.
 * Items and cluster keys belong to the index that returned them.
 */
export function createIndex(reports) {
  const places = new Map();
  let mappedCount = 0;
  for (const report of reports) {
    const { lat, lng } = report.position ?? {};
    if (!Number.isFinite(lat) || !Number.isFinite(lng) ||
        Math.abs(lat) > 90 || Math.abs(lng) > 180) continue;
    const key = `${lat},${lng}`;
    if (!places.has(key)) places.set(key, []);
    places.get(key).push(report);
    mappedCount++;
  }

  // One input point per place avoids inventing offsets for coincident reports.
  // Supercluster's point_count then counts places. Sum report counts separately.
  const points = Array.from(places, ([key, rows]) => {
    const { lng, lat } = rows[0].position;
    return {
      type: 'Feature',
      id: rows[0].id,
      geometry: { type: 'Point', coordinates: [lng, lat] },
      properties: { key, count: rows.length }
    };
  });
  // Supercluster seeds groups in input order. Sorting the results tray must
  // never shuffle groups when the same set of reports is indexed again.
  points.sort((a, b) => a.geometry.coordinates[0] - b.geometry.coordinates[0] ||
                       a.geometry.coordinates[1] - b.geometry.coordinates[1]);
  const tree = new Supercluster({
    extent: 256, // Google Maps CSS pixel scale, independent of device pixel ratio.
    radius: 61,
    maxZoom: MAX_ZOOM,
    map: ({ count }) => ({ count }),
    reduce: (total, child) => { total.count += child.count; }
  }).load(points);

  // Keep item references stable while panning. The same position can appear
  // in hundreds of animation frames without recomputing its membership.
  const items = new Map();
  function itemFor(feature) {
    const { id, properties: { cluster, count, key } } = feature;
    const itemKey = cluster ? `c:${id}` : key;
    if (items.has(itemKey)) return items.get(itemKey);
    const [lng, lat] = feature.geometry.coordinates;
    const kind = cluster ? 'cluster' : count > 1 ? 'stack' : 'single';
    const item = { key: itemKey, kind, id, count, lng, lat };
    items.set(itemKey, item);
    return item;
  }

  return {
    mappedCount,
    locationCount: places.size,
    // Query a viewport by [west, south, east, north]. Coordinates are degrees.
    query(bounds, zoom) {
      return tree.getClusters(bounds, Math.min(MAX_ZOOM, Math.floor(zoom))).map(itemFor);
    },
    members(item) {
      if (item.kind !== 'cluster') return places.get(item.key).slice();
      return tree.getLeaves(item.id, Infinity).flatMap(leaf => places.get(leaf.properties.key));
    },
    // MAX_ZOOM + 1 means the points never split at a supported zoom.
    // In that case show the member list instead of zooming any farther.
    expansion(item) {
      return item.kind === 'cluster' ? tree.getClusterExpansionZoom(item.id) : null;
    },
    children(item) {
      return item.kind === 'cluster' ? tree.getChildren(item.id).map(itemFor) : [];
    }
  };
}
