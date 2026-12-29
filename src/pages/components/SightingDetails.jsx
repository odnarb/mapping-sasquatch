import { dateLabel, locationLabel } from '../../reports';

export function SightingDetails({ report, marker }) {
  const r = report || marker?.report;
  if (!r) return null;
  const raw = r.raw_date_fields || {};
  return <div className="listing-content">
    <h2>{r.title}</h2>
    <p>{r.classification} · {dateLabel(r)}</p>
    <p>{locationLabel(r)}</p>
    {r.region_label && <p>{r.region_label}{r.county ? ` · ${r.county}` : ''}</p>}
    <p className="report-muted">Published date wording: {[raw.year, raw.month, raw.date, raw.season].filter(Boolean).join(' · ') || 'Not provided'}</p>
    {r.reported_date?.basis === 'published_fields_only' && <p className="report-muted">Date reflects published fields; it has not been independently verified.</p>}
    {r.boundary_rings?.length > 0 && <p className="report-muted">The shaded area is the source’s approximate location boundary.</p>}
    <a href={r.source_url} target="_blank" rel="noopener noreferrer">Open BFRO report #{r.id}</a>
    {'observed' in r && <><h3>Reported observation</h3><p className="report-prose">{r.observed || (r.status === 'archived' ? 'This report is unavailable on the current source website.' : 'No observation text was published in the saved source.')}</p></>}
    {r.follow_up && <><h3>Investigator follow-up</h3><p className="report-prose">{r.follow_up}</p></>}
    {r.provenance && <p className="report-muted">Source retrieved {r.provenance.retrieved_at.slice(0, 10)}. Locations and dates are source reports, not independently verified events.</p>}
  </div>;
}
