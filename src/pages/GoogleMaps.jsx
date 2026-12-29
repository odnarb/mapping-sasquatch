import { useCallback, useEffect, useMemo, useState } from 'react';
import { APIProvider, Map } from '@vis.gl/react-google-maps';
import StatePolygonsMap from '../../data/US-States-Polygons-Map.json';
import StatePolygonsLayer from './components/StatePolygonsLayer';
import FootMarker from './components/FootMarker';
import SelectedReportLayer from './components/SelectedReportLayer';
import { SightingDetails } from './components/SightingDetails';
import { filterReports, dateLabel, locationLabel } from '../reports';
import './reports.css';

const PAGE_SIZE = 50;
const BASE = `${import.meta.env.BASE_URL}bfro-reviewed/`;

export default function GoogleMaps() {
  const [dataset, setDataset] = useState(null);
  const [error, setError] = useState('');
  const [activeState, setActiveState] = useState('');
  const [query, setQuery] = useState('');
  const [page, setPage] = useState(0);
  const [selectedId, setSelectedId] = useState(null);
  const [detail, setDetail] = useState(null);
  const [detailError, setDetailError] = useState('');
  const [mapError, setMapError] = useState(false);
  const apiKey = import.meta.env.VITE_GOOGLE_MAPS_API_KEY;

  useEffect(() => {
    const controller = new AbortController();
    fetch(`${BASE}index.json`, { signal: controller.signal }).then(response => {
      if (!response.ok) throw new Error('Report data is unavailable.');
      return response.json();
    }).then(setDataset).catch(e => { if (e.name !== 'AbortError') setError(e.message); });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (!selectedId) return;
    const controller = new AbortController();
    fetch(`${BASE}reports/${selectedId}.json`, { signal: controller.signal }).then(response => {
      if (!response.ok) throw new Error('Could not load this report.');
      return response.json();
    }).then(setDetail).catch(e => { if (e.name !== 'AbortError') setDetailError(e.message); });
    return () => controller.abort();
  }, [selectedId]);

  const selectReport = useCallback(id => {
    setSelectedId(id);
    setDetail(null);
    setDetailError('');
  }, []);
  const changeRegion = useCallback(code => {
    setActiveState(code);
    setPage(0);
    selectReport(null);
  }, [selectReport]);
  const filtered = useMemo(() => filterReports(dataset?.reports || [], activeState, query), [dataset, activeState, query]);
  const mapped = useMemo(() => filtered.filter(r => r.position), [filtered]);
  const selected = detail?.id === selectedId ? detail : dataset?.reports.find(r => r.id === selectedId);
  // Pagination affects the list only; show all points for the chosen region/search.
  const markers = activeState || query.trim() ? mapped : selected?.position ? [selected] : [];

  return <div className="report-explorer">
    <aside className="report-panel" aria-label="BFRO reports">
      <h1>Explore reports</h1>
      {dataset && <p className="report-muted">{dataset.metadata.total.toLocaleString()} reports · source snapshot {dataset.metadata.source_snapshot}</p>}
      <label htmlFor="report-region">State or province</label>
      <select id="report-region" value={activeState} onChange={e => changeRegion(e.target.value)}>
        <option value="">All regions</option>
        {dataset?.metadata.regions.map(r => <option key={r.code} value={r.code}>{r.label} ({r.count})</option>)}
      </select>
      <label htmlFor="report-search">Search by report number, title, county or town</label>
      <input id="report-search" type="search" value={query} onChange={e => { setQuery(e.target.value); setPage(0); selectReport(null); }} />
      {error && <p role="alert">{error}</p>}
      {!dataset && !error && <p role="status">Loading reports…</p>}
      {dataset && <>
        <p role="status" className="report-muted">{filtered.length.toLocaleString()} matches · {mapped.length.toLocaleString()} with map points. Locations are approximate.</p>
        {!activeState && !query.trim() && <p className="report-muted">Choose a region or search to show map points.</p>}
        {selected && <section className="selected-report" aria-label="Selected report">
          <button onClick={() => selectReport(null)}>Close report</button>
          <SightingDetails report={selected} />
          {!detail && !detailError && <p role="status">Loading report text…</p>}
          {detailError && <p role="alert">{detailError}</p>}
        </section>}
        <ul className="report-results">
          {filtered.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE).map(report => <li key={report.id}>
            <button className={report.id === selectedId ? 'report-result selected' : 'report-result'} onClick={() => selectReport(report.id)} aria-pressed={report.id === selectedId}>
              <strong>{report.title}</strong>
              <span>{dateLabel(report)} · {report.classification || 'Class unspecified'}</span>
              <span>{locationLabel(report)}</span>
            </button>
          </li>)}
        </ul>
        {!filtered.length && <p>No matching reports.</p>}
        {filtered.length > PAGE_SIZE && <nav className="report-pagination" aria-label="Report pages">
          <button disabled={page === 0} onClick={() => setPage(p => p - 1)}>Previous</button>
          <span>{page + 1} / {Math.ceil(filtered.length / PAGE_SIZE)}</span>
          <button disabled={(page + 1) * PAGE_SIZE >= filtered.length} onClick={() => setPage(p => p + 1)}>Next</button>
        </nav>}
      </>}
    </aside>
    <div className="report-map advanced-marker">
      {apiKey && !mapError ? <APIProvider apiKey={apiKey} libraries={['marker']} onError={() => setMapError(true)}>
        <Map mapId="e0540ff806c06586" defaultCenter={{ lat: 39, lng: -98 }} defaultZoom={4} gestureHandling="greedy">
          <StatePolygonsLayer StatePolygonsMap={StatePolygonsMap} activeState={activeState} onToggleState={changeRegion} setSelectedMarkerId={selectReport} />
          {markers.map(report => <FootMarker key={report.id} marker={{ id: report.id, title: report.title, position: report.position, report }}
            isSelected={selectedId === report.id} showBubble={false} onSelect={() => selectReport(report.id)} />)}
          <SelectedReportLayer report={selected} visibleReports={markers} />
        </Map>
      </APIProvider> : <p className="map-unavailable">The map is unavailable. You can still search and read every report.</p>}
    </div>
  </div>;
}
