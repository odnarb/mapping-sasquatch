import { useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router'
import { LuArrowRight, LuChevronRight, LuExternalLink, LuX } from 'react-icons/lu'
import { countLabel, defaults, filterIndex, peninsula, reportCount, withinRange } from './model'
import { RegionSelect } from './Controls'
import { ReportRows } from './ReportList'
import { matchesBucket } from './analysis/metrics'

const titles = { filters: 'Filters', menu: 'Explore', saved: 'Saved reports', guide: 'Map key' }

export function Panel({ type, close, archive, bookmarks, chooseSaved, viewSaved, example, open, error, retry, ...props }) {
  const dialog = useRef(null)
  const { saved, toggleSave, temporary } = bookmarks
  const metadata = archive?.metadata
  useEffect(() => {
    const node = dialog.current
    node.showModal()
    return () => node.close()
  }, [type])
  return <dialog className="ar-panel" ref={dialog} aria-labelledby="ar-panel-heading" onCancel={close}
    onClick={e => { if (e.target === dialog.current) close() }}>
    <div>
      <header>
        <h2 id="ar-panel-heading">{titles[type]}</h2>
        <button aria-label="Close dialog" onClick={close}><LuX/></button>
      </header>
      {type === 'filters' && <FilterForm archive={archive} saved={saved} {...props}/>}
      {type === 'menu' && <div className="ar-menu" onClick={e => { if (e.target.closest('a')) close() }}>
        <p className="ar-kicker">Mapping Sasquatch</p>
        <Link to="/about">About this project <LuChevronRight/></Link>
        <Link to="/sources">Browse sources <LuChevronRight/></Link>
        <Link to="/bobbie-short">Bobbie Short collection <LuChevronRight/></Link>
        <Link to="/submit-report">Record an encounter <LuChevronRight/></Link>
        <Link to="/donate">Support the project <LuChevronRight/></Link>
        <p className="ar-kicker">Explore the map</p>
        <button onClick={() => open('guide')}>Map key <LuChevronRight/></button>
        {example ? <>
          <button onClick={() => example('home')}>National overview <LuArrowRight/></button>
          <button onClick={() => example(peninsula)}>Olympic Peninsula, Washington <LuArrowRight/></button>
          <button onClick={() => example(65667)}>Ozette Lake, Washington <LuArrowRight/></button>
          <button onClick={() => example(1680)}>Three reports at one point <LuArrowRight/></button>
        </> : <Link to="/">Open Atlas <LuArrowRight/></Link>}
      </div>}
      {!archive && type !== 'menu' && <div className="ar-saved">
        <p role="status">{error || 'Opening the map index…'}</p>
        {error && <button className="ar-action" onClick={retry}>Try again</button>}
      </div>}
      {archive && type === 'saved' && <div className="ar-saved">
        <p>{temporary ? 'Saved for this session only. Browser storage is unavailable.' :
          saved.size ? 'Stored in this browser on this device.' : 'Use the bookmark in a report or Field notes to save it in this browser.'}</p>
        {!!saved.size && <>
          <button className="ar-action" onClick={viewSaved}>Explore saved reports <LuArrowRight/></button>
          <ReportRows reports={[...saved].reverse().map(id => archive.byId.get(id)).filter(Boolean)}
            saved={saved} onPick={chooseSaved} onSave={toggleSave}/>
        </>}
      </div>}
      {metadata && type === 'guide' && <div className="ar-info">
        <h3>Map coverage</h3>
        <p>Atlas currently draws on the BFRO collection. <Link className="ar-link" onClick={close} to="/sources">Browse all sources <LuArrowRight/></Link></p>
        <p>{countLabel(metadata.with_points)} reports have map points. The remaining {countLabel(metadata.total - metadata.with_points)} appear in lists and eligible charts. A search checks titles, places and report numbers.</p>
        <p>Positions and dates reflect the source and our review. They are unverified. Treat markers and shaded boundaries as approximate areas. The artwork illustrates landscapes.</p>
        <a className="ar-link" href="https://www.bfro.net/GDB/" target="_blank" rel="noopener noreferrer">Visit the BFRO archive <LuExternalLink/></a>
        <h3>Reading the map</h3>
        <p>Choose a numbered circle to zoom into a group. Reports at the same point spread out so you can select one. The connecting lines lead back to the shared location.</p>
        <p>Density represents the concentration of mapped reports. Reporting activity varies by place and time.</p>
        {['A', 'B', 'C'].map(cls => <div key={cls}><span className={'ar-class is-' + cls}>{cls}</span>BFRO Class {cls}</div>)}
        <p>Classes are assigned by the BFRO. The list keeps the original classification for each record.</p>
      </div>}
    </div>
  </dialog>
}

function FilterForm({ archive, filters, saved, range, bucket, axis, apply }) {
  const [draft, setDraft] = useState(filters)
  const [years, setYears] = useState(range)
  const [band, setBand] = useState(bucket)
  const change = patch => setDraft(current => ({ ...current, ...patch }))
  const counties = useMemo(() => [...new Set(archive.all.filter(r => r.region === draft.region)
    .map(r => r.county).filter(Boolean))].sort(), [draft.region, archive])
  const count = useMemo(() => withinRange(filterIndex(archive.all, draft, saved), years)
    .filter(r => !band || matchesBucket(r, axis, band)).length, [archive, draft, years, saved, axis, band])
  const choices = (key, values) => <div className="ar-choices">{values.map(v => {
    const active = draft[key].includes(v)
    return <button key={v} type="button" aria-pressed={active}
      onClick={() => change({ [key]: active ? draft[key].filter(item => item !== v) : [...draft[key], v] })}>{v}</button>
  })}</div>
  return <form className="ar-form" onSubmit={event => { event.preventDefault(); apply(draft, years, band) }}>
    <div>
      <label>Search<input placeholder="Place, keyword or report #" type="search" value={draft.search} onChange={e => change({ search: e.target.value })}/></label>
      <label>Region<RegionSelect regions={archive.metadata.regions} value={draft.region} change={region => change({ region, county: '' })}/></label>
      {!!counties.length && <label>County or district
        <select value={draft.county} onChange={e => change({ county: e.target.value })}>
          <option value="">All counties and districts</option>
          {draft.region === 'WA' && <option value={peninsula}>Olympic Peninsula · 4 counties</option>}
          {counties.map(name => <option key={name}>{name}</option>)}
        </select>
      </label>}
      <fieldset><legend>BFRO class</legend>{choices('classes', ['A', 'B', 'C'])}</fieldset>
      <fieldset><legend>Season</legend>{choices('seasons', ['Spring', 'Summer', 'Fall', 'Winter', 'Unknown'])}</fieldset>
      <label>Map location<select value={draft.points} onChange={e => change({ points: e.target.value })}>
        <option value="">All reports</option><option value="mapped">Mapped</option><option value="unmapped">List only</option>
      </select></label>
      <label className="ar-checkbox"><input type="checkbox" checked={draft.savedOnly} onChange={e => change({ savedOnly: e.target.checked })}/>Saved reports only</label>
      <div className="ar-active">
        {years && <button type="button" onClick={() => setYears(null)}>{years.join('–')}<LuX/></button>}
        {band && <button type="button" onClick={() => setBand('')}>{band}<LuX/></button>}
      </div>
    </div>
    <footer>
      <button type="button" className="ar-link" onClick={() => { setDraft(defaults); setYears(null); setBand('') }}>Reset all</button>
      <button type="submit" className="ar-action">Show {reportCount(count)} <LuArrowRight/></button>
    </footer>
  </form>
}
