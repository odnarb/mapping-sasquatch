import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router'
import {
  LuArrowLeft, LuArrowRight, LuArrowUpRight, LuBookmark, LuList,
  LuMap, LuMapPin, LuSearch, LuX,
} from 'react-icons/lu'
import { artwork } from '../artwork'
import { byEdition, dateFor, featureFor, locationFor, nearbyAccounts, openingExcerpt, titleFor } from './fieldGuide'
import './notes.css'

function Source({report}) {
  const url = report.url ?? report.source_url
  const label = `BFRO #${report.id}`
  return url && report.status !== 'archived' ?
    <a href={url} target="_blank" rel="noopener noreferrer">{label} <LuArrowUpRight aria-hidden /></a> :
    <span>{label} · Archived</span>
}

function Cover({story, region}) {
  return <figure className="fn-art">
    <img src={story?.image || artwork(region)}
      alt={story ? `An illustrated interpretation of ${story.place}` : ''} />
    <figcaption>{story ? `AI illustration · ${story.place}` : 'Series artwork · AI illustration'}</figcaption>
  </figure>
}

function ReportLink({report, current, onPick, suffix}) {
  const story = featureFor(report)
  return <button className="fn-row" aria-current={current ? 'true' : undefined}
    onClick={() => onPick(report.id)}>
    {story && <img src={story.image} alt="" />}
    <span>{titleFor(report)}
      <small>{[dateFor(report), locationFor(report), suffix].filter(Boolean).join(' · ')}</small>
    </span>
    <LuArrowRight aria-hidden />
  </button>
}

function Contents({reports, selectedId, onPick, onClose}) {
  const dialog = useRef(null)
  const [query, setQuery] = useState('')
  const [limit, setLimit] = useState(30)
  const matches = useMemo(() => {
    if (!query.trim()) return reports
    const terms = query.trim().toLowerCase().split(/\s+/)
    return reports.filter(r => {
      const text = [titleFor(r), r.title, r.nearest_town, r.state, r.region, r.county,
        r.date, featureFor(r)?.place, '#' + r.id].filter(Boolean).join(' ').toLowerCase()
      return terms.every(term => text.includes(term))
    })
  }, [query, reports])

  useEffect(() => {
    const element = dialog.current
    element.showModal()
    return () => element.close()
  }, [])

  return <dialog className="fn-index" aria-labelledby="fn-index-title" ref={dialog}
    onCancel={onClose} onClick={event => { if (event.target === event.currentTarget) onClose() }}>
    <div>
      <div className="fn-index-top">
        <div><h2 id="fn-index-title">Field notes</h2>
          <button onClick={onClose} aria-label="Close contents"><LuX aria-hidden /></button>
        </div>
        <label><LuSearch aria-hidden />
          <input type="search" placeholder="Title, place, year or report #" aria-label="Search field notes"
            value={query} onChange={e => { setQuery(e.target.value); setLimit(30) }} />
        </label>
        <small role="status">{matches.length.toLocaleString()} {matches.length === 1 ? 'account' : 'accounts'} from BFRO</small>
        <Link className="fn-collection" to="/bobbie-short">Read the Bobbie Short collection <LuArrowRight/></Link>
      </div>
      <div className="fn-index-list" key={query}>
        {matches.slice(0, limit).map(r => <ReportLink key={r.id} report={r} onPick={onPick}
          current={Number(r.id) === Number(selectedId)} />)}
        {matches.length > limit && <button className="fn-more" onClick={() => setLimit(limit + 30)}>Show more accounts</button>}
        {!matches.length && <button className="fn-more" onClick={() => setQuery('')}>Clear search</button>}
      </div>
    </div>
  </dialog>
}

function Facts({report}) {
  return <p className="fn-facts">
    <span>{dateFor(report)}</span>
    <span>{locationFor(report)}</span>
    <span>{report.classification || (report.cls ? 'Class ' + report.cls : 'Unclassified')}</span>
  </p>
}

function Accuracy({report}) {
  const text = report.map_status === 'source_reported_site' ? 'Reported site · Accuracy unknown' :
    report.position ? 'Approximate location · Accuracy unknown' :
      report.boundary_rings?.length ? 'Approximate area only' : 'No usable map location'
  return <p className="fn-accuracy"><LuMapPin aria-hidden /> {text}</p>
}

function Nearby({report, reports, onPick}) {
  const nearby = useMemo(() => nearbyAccounts(report, reports), [report, reports])
  if (!nearby.length) return null
  return <section className="fn-nearby">
    <h2>{report.position ? 'Nearby accounts' : 'In the same county'}</h2>
    {report.position && <p>Distances are between approximate map points.</p>}
    {nearby.map(({item, miles}) => {
      const distance = miles === undefined ? null : !miles ? 'Same map point' :
        miles < 1 ? 'Under 1 mi' : `${Math.round(miles)} mi`
      return <ReportLink key={item.id} report={item} suffix={distance} onPick={onPick} />
    })}
  </section>
}

function Transcript({report, loading, error, retry}) {
  if (error) return <div className="fn-problem" role="alert">
    <p>{error}</p><button className="fn-cta" onClick={retry}>Try again</button>
  </div>
  if (loading) return <p className="fn-status" role="status">Loading the full account…</p>
  const fields = report.source_fields || {}
  const context = [
    ['Location details', fields.location_details],
    ['Time and conditions', fields.time_and_conditions],
    ['Environment', fields.environment],
    ['Other witnesses', fields.other_witnesses],
    ['Also noticed', fields.also_noticed],
  ].filter(([,text]) => text)
  const date = report.raw_date_fields || {}
  const wording = [date.year, date.season, date.month, date.date].filter(Boolean).join(' · ')
  return <>
    <section className="fn-prose">
      <h2>Reported observation</h2>
      <p>{report.observed || (report.status === 'archived' ?
        'This archived entry has no accessible account in the BFRO collection.' :
        'The saved source contains no observation text.')}</p>
      {context.length > 0 && <details>
        <summary>Details from the original report</summary>
        {context.map(([name, text]) => <div key={name}><h3>{name}</h3><p>{text}</p></div>)}
      </details>}
      {report.follow_up && <><h2>Investigator follow-up</h2><p>{report.follow_up}</p></>}
    </section>
    <div className="fn-citation">
      <h2>Source</h2>
      {report.map_note && <p>Location review · {report.map_note}</p>}
      <p><Source report={report} /> · {report.sourceTitle || report.title}</p>
      {wording && <p>Original date fields · {wording}</p>}
      {report.provenance?.retrieved_at && <p>Retrieved {report.provenance.retrieved_at.slice(0,10)}</p>}
      <p>Dates and locations come from the source records. The archive does not independently verify encounters.</p>
    </div>
  </>
}

function Turn({previous, next, onPick}) {
  if (!next) return null
  const story = featureFor(next)
  return <div className="fn-turn">
    {previous && <button aria-label="Previous account" title={titleFor(previous)} onClick={() => onPick(previous.id)}>
      <LuArrowLeft aria-hidden />
    </button>}
    <button className="fn-next" onClick={() => onPick(next.id)}>
      {story && <img src={story.image} alt="" />}
      <span><small>Next account</small><span>{titleFor(next)}</span></span>
      <LuArrowRight aria-hidden />
    </button>
  </div>
}

export default function FieldNotes({reports, allReports, selected, onSelect, onMap, onSave,
  saved, loading, error, retry, autoRead = false}) {
  const sequence = useMemo(() => byEdition(reports), [reports])
  const report = selected || sequence[0]
  const id = Number(report?.id)
  const [contents, setContents] = useState(false)
  const [readMode, setReadMode] = useState(null)
  const reader = useRef(null)
  const heading = useRef(null)
  const lastId = useRef(null)
  const reading = !report?.indexOnly && (readMode?.id === id ? readMode.reading : autoRead)
  useEffect(() => {
    if (!selected && sequence.length) onSelect(Number(sequence[0].id))
  }, [selected, sequence, onSelect])
  useLayoutEffect(() => {
    if (!reader.current) return
    reader.current.scrollTop = 0
    if (lastId.current !== null) heading.current?.focus({preventScroll:true})
    lastId.current = id
  }, [id, reading])
  if (!report) return <section className="field-notes fn-empty">
    <h1>Field notes</h1><p role="status">{allReports.length ?
      'No accounts match these filters. Change your filters in the Atlas to see more reports.' :
      'Loading the report archive…'}</p>
  </section>
  const story = featureFor(report)
  const excerpt = story ? story.quote : openingExcerpt(report)
  const index = sequence.findIndex(r => Number(r.id) === id)
  const previous = index >= 0 && sequence.length > 1 ? sequence.at(index - 1) : null
  const next = previous ? sequence[(index + 1) % sequence.length] : index < 0 ? sequence[0] : null
  const title = titleFor(report)
  const long = title.length > 80 ? 'fn-long' : title.length > 42 ? 'fn-medium' : ''
  const choose = nextId => {
    setContents(false)
    if (Number(nextId) !== id) {
      setReadMode(null)
      onSelect(Number(nextId))
    }
  }
  const toggle = () => setReadMode({id, reading: !reading})
  const bookmarked = saved.has(id)
  const showMap = Boolean(report.position || report.boundary_rings?.length)
  const source = <Source report={report} />
  const noExcerpt = loading ? 'Loading the account…' : report.status === 'archived' ?
    'The original report is unavailable.' : report.indexOnly ?
      'The full account is published by BFRO.' : 'Open the account to read the original report.'
  return <section className="field-notes" ref={reader} aria-label="Field notes">
    <Cover story={story} region={report.region} />
    <article className={reading ? 'fn-page fn-reading' : 'fn-page'}>
      <div className="fn-edition">
        {reading ?
          <button onClick={toggle}><LuArrowLeft aria-hidden />Summary</button> :
          <button onClick={() => setContents(true)} aria-haspopup="dialog" disabled={!sequence.length}>
            <LuList aria-hidden />{reports.length === allReports.length ? 'Browse reports' : 'Filtered accounts'}
          </button>}
        {reading ? source :
          <span>{index < 0 ? 'Outside filters' : `${(index + 1).toLocaleString()} / ${sequence.length.toLocaleString()}`}</span>}
      </div>
      <div className="fn-copy">
        <h1 className={long} tabIndex={-1} ref={heading}>{title}</h1>
        <Facts report={report} />
        {(reading || !story) && <Accuracy report={report} />}
        {!reading && (story ? <>
          <p className="fn-deck">{story.deck}</p>
          <blockquote>“{story.quote}”</blockquote>
        </> : excerpt ? <blockquote className="fn-preview">“{excerpt}”</blockquote> :
          <p className="fn-noexcerpt">{noExcerpt}</p>)}
        <div className="fn-actions">
          {report.indexOnly && report.url && <a className="fn-cta" href={report.url} target="_blank" rel="noopener noreferrer">
            Read at BFRO <LuArrowUpRight aria-hidden />
          </a>}
          {!report.indexOnly && !reading && <button className="fn-cta" onClick={toggle}>
            {report.status === 'archived' ? 'View record' : 'Read account'} <LuArrowRight aria-hidden />
          </button>}
          {showMap && <button onClick={() => onMap(id)}><LuMap aria-hidden /> View map</button>}
          <button className="fn-save" onClick={() => onSave(id)} aria-pressed={bookmarked}
            aria-label={bookmarked ? 'Remove saved report' : 'Save report'}
            title={bookmarked ? 'Remove saved report' : 'Save report'}>
            <LuBookmark aria-hidden fill={bookmarked ? 'currentColor' : 'none'} />
          </button>
        </div>
        {reading ? <Transcript report={report} loading={loading} error={error} retry={retry} /> : <div className="fn-source">
          {excerpt ? 'Witness excerpt from ' : 'Source · '}{source}
        </div>}
        {(reading || report.indexOnly) && <Nearby report={report} reports={reports} onPick={choose} />}
        {reading && <button className="fn-summary" onClick={toggle}><LuArrowLeft aria-hidden /> Back to summary</button>}
      </div>
      <Turn previous={previous} next={next} onPick={choose} />
    </article>
    {contents && <Contents reports={sequence} selectedId={id} onPick={choose} onClose={() => setContents(false)} />}
  </section>
}
