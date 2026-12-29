import { useMemo, useState } from 'react'
import {
  LuArrowLeft, LuArrowRight, LuArrowUpDown, LuBookmark, LuChevronDown,
  LuChevronRight, LuExternalLink, LuMapPin, LuMapPinOff, LuX,
} from 'react-icons/lu'
import { locationLabel } from '../reports'
import { countLabel, reportCount, sortRows } from './model'

export function ReportRows({ reports, selected, saved, onPick, onSave }) {
  const [limit, setLimit] = useState(40)
  return <>
    {reports.slice(0, limit).map(r => <div className="ar-row" key={r.id}>
      <button className="ar-pick" aria-current={selected?.id === r.id ? 'true' : undefined} onClick={() => onPick(r.id)}>
        <span className={`ar-class is-${r.cls}`} aria-label={r.classification}>{r.cls}</span>
        <span className="ar-label">
          <strong>{r.title}</strong>
          <small>
            {!r.position && <LuMapPinOff title="List only" aria-label="List only"/>}
            {r.date} · {r.county ? r.county.replace(/ County$/, ' Co.') + ', ' + r.region.replace('CA-', '') : r.state}
          </small>
        </span>
        {!onSave && (saved.has(r.id) ? <LuBookmark fill="currentColor" aria-label="Saved"/> : <LuChevronRight/>)}
      </button>
      {onSave && <button className="ar-remove" aria-label={`Unsave report #${r.id}`} onClick={() => onSave(r.id)}>
        <LuBookmark fill="currentColor"/>
      </button>}
    </div>)}
    {limit < reports.length && <button className="ar-more" onClick={() => setLimit(limit + 40)}>Show more reports <LuChevronDown/></button>}
  </>
}

export function ReportList({ rows, selected, saved, onPick, grouped, clearGroup, clearFilters }) {
  const [order, setOrder] = useState('Newest')
  const sorted = useMemo(() => sortRows(rows, order), [rows, order])
  const mapped = useMemo(() => rows.filter(r => r.position).length, [rows])
  return <>
    <div className="ar-summary">
      <div role="status">
        <strong>{reportCount(rows.length)}</strong>
        {grouped ? <button className="ar-group" onClick={clearGroup}>Selected group <LuX/></button>
          : <small>{countLabel(mapped)} mapped <i>·</i> {countLabel(rows.length - mapped)} list only</small>}
      </div>
      <label className="ar-sort">
        <LuArrowUpDown/>{order}<LuChevronDown/>
        <select aria-label="Order reports" value={order} onChange={e => setOrder(e.target.value)}>
          {['Newest', 'Oldest', 'Region', 'Report #'].map(text => <option key={text}>{text}</option>)}
        </select>
      </label>
    </div>
    {!!rows.length && <div className="ar-results" key={order + '-' + sorted[0].id + '-' + sorted.length}>
      <ReportRows reports={sorted} selected={selected} saved={saved} onPick={onPick}/>
    </div>}
    {!rows.length && <div className="ar-empty">
      <p>No reports match this selection.</p>
      <button className="ar-action" onClick={clearFilters}>Clear all filters</button>
    </div>}
  </>
}

export function ReportDetail({ detail, saved, onSave, close, read, locate }) {
  const { selected: r, error, loading, retry } = detail
  const originalLink = r.indexOnly && r.url
  const raw = r.raw_date_fields || {}
  const original = [raw.year, raw.month, raw.date, raw.season].filter(Boolean).join(' · ')
  return <section className="ar-detail" aria-label="Report details">
    <div className="ar-detail-nav">
      <button onClick={close}><LuArrowLeft/>Reports</button>
      <button aria-pressed={saved.has(r.id)} onClick={() => onSave(r.id)}>
        <LuBookmark fill={saved.has(r.id) ? 'currentColor' : 'none'}/>{saved.has(r.id) ? 'Saved' : 'Save'}
      </button>
    </div>
    <article key={r.id}>
      <div className="ar-kicker">BFRO #{r.id} · {r.classification}</div>
      <h1>{r.title}</h1>
      <div className="ar-meta">{r.date} · {[r.county, r.state].filter(Boolean).join(', ')}</div>
      <p className="ar-location">{r.position ? <LuMapPin/> : <LuMapPinOff/>}{locationLabel(r)}</p>
      <div className="ar-action-row">
        {originalLink ?
          <a className="ar-action" href={r.url} target="_blank" rel="noopener noreferrer">Read at BFRO <LuExternalLink/></a> :
          <button className="ar-action" onClick={read}>{r.indexOnly ? 'View' : 'Read'} in Field notes <LuArrowRight/></button>}
        {r.position && <button className="ar-outline" onClick={locate}>Locate</button>}
      </div>
      {loading && <p role="status">Opening report…</p>}
      {error && <p role="alert">{error} <button className="ar-link" onClick={retry}>Retry</button></p>}
      {r.observed && <><h2>Witness account</h2><p className="ar-prose">{r.observed}</p></>}
      {r.indexOnly && !r.url && <p>The original report is unavailable.</p>}
      {!r.indexOnly && !loading && !error && !r.observed && <p>The saved source has no witness statement.</p>}
      {r.follow_up && <><h2>Investigator follow-up</h2><p className="ar-prose">{r.follow_up}</p></>}
      <footer>
        {r.map_note && <p>Location review · {r.map_note}</p>}
        {r.sourceTitle !== r.title && <p>Published headline · {r.sourceTitle}</p>}
        {r.nearest_town && <p>Nearest town · {r.nearest_town}</p>}
        {original && <p>Published date wording · {original}</p>}
        {r.boundary_rings?.length > 0 && <p>The shaded boundary indicates the approximate area provided by the source.</p>}
        {r.provenance?.retrieved_at && <p>Retrieved {r.provenance.retrieved_at.slice(0, 10)}. Dates and locations have not been independently verified.</p>}
        {originalLink ? <button className="ar-link" onClick={read}>View in Field notes <LuArrowRight/></button> :
          r.url && <a className="ar-link" href={r.url} target="_blank" rel="noopener noreferrer">BFRO report #{r.id} <LuExternalLink/></a>}
      </footer>
    </article>
  </section>
}
