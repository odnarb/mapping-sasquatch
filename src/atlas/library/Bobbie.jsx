import { useEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router'
import {
  LuArrowLeft, LuArrowRight, LuBookOpen, LuCheck, LuChevronLeft, LuChevronRight,
  LuDownload, LuFileUp, LuLink2, LuSearch,
} from 'react-icons/lu'
import { count, label, pageRef, prepareCatalog, readLocalBook, searchCatalog } from './catalog'
import './bobbie.css'

const filename = 'Bobbie-Short-accounts-reviewed.json'
const local = import.meta.env.DEV && ['localhost', '127.0.0.1', '[::1]'].includes(location.hostname)
const base = import.meta.env.BASE_URL
const defaultId = 'bs-p1-0011-005-00000'
const batch = 30
const empty = { query: '', type: '', part: '', facet: '' }

export default function Bobbie() {
  const [index, setIndex] = useState(null)
  const [book, setBook] = useState(null)
  const [problem, setProblem] = useState(false)
  const [attempt, retry] = useState(0)
  const [loadingBook, setLoadingBook] = useState(local)
  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    async function open() {
      try {
        const response = await fetch(base + 'bobbie-short/index.json', { signal })
        if (!response.ok) throw new Error()
        const catalog = await response.json()
        if (!catalog.metadata?.total || catalog.accounts?.length !== catalog.metadata.total) throw new Error()
        if (signal.aborted) return
        setIndex(catalog)
        if (local) {
          try {
            const file = await fetch(base + 'data/' + filename, { signal })
            if (!file.ok) return
            const narratives = await readLocalBook(catalog, file)
            if (!signal.aborted) setBook(narratives)
          } catch { /* Metadata remains available when the local book is missing. */ }
          finally { if (!signal.aborted) setLoadingBook(false) }
        }
      } catch {
        if (!signal.aborted) setProblem(true)
      }
    }
    open()
    return () => controller.abort()
  }, [attempt])

  if (!index) return <section className="bs-catalog" role="status">
    <h1>Bobbie Short</h1>
    {problem ? <p>The catalog is unavailable. <button className="bs-text" onClick={() => {
      setProblem(false)
      retry(n => n + 1)
    }}>Try again</button></p> : <p>Opening the catalog…</p>}
  </section>
  return <Library index={index} book={book} setBook={setBook} loadingBook={loadingBook}/>
}

function Library({ index, book, setBook, loadingBook }) {
  const { metadata } = index
  const [params, setParams] = useSearchParams()
  const id = params.get('account')
  const [filters, setFilters] = useState(empty)
  const [mobileRead, setMobileRead] = useState(!!id)
  const panel = useRef(null)
  const list = useRef(null)
  const all = useMemo(() => prepareCatalog(index, book), [index, book])
  const byId = useMemo(() => new Map(all.map(a => [a.id, a])), [all])
  const types = useMemo(() => [...new Set(all.map(a => a.type))].sort(), [all])
  const matches = useMemo(() => searchCatalog(all, filters), [all, filters])
  const filtered = Object.values(filters).some(Boolean)
  const preferred = id || (!filtered && defaultId)
  const selected = matches.find(a => a.id === preferred) || matches[0]
  const current = matches.indexOf(selected)
  const last = Math.ceil(matches.length / batch) - 1
  const activePage = Math.floor(current / batch)
  const start = activePage * batch

  function filter(patch) {
    setFilters(f => ({ ...f, ...patch }))
    setMobileRead(false)
    if (id) setParams({}, { replace: true })
  }
  function choose(next, related = false) {
    if (related && !matches.some(a => a.id === next)) setFilters(empty)
    setParams({ account: next }, { replace: !related })
    setMobileRead(true)
    if (window.matchMedia('(max-width: 760px)').matches) {
      requestAnimationFrame(() => panel.current?.scrollIntoView({ block: 'start' }))
    }
  }
  useEffect(() => {
    const element = list.current
    if (!element) return
    const active = element.querySelector('[aria-current]')
    if (!active) element.scrollTop = 0
    else if (active.offsetTop < element.scrollTop ||
      active.offsetTop + active.offsetHeight > element.scrollTop + element.clientHeight) {
      element.scrollTop = Math.max(0, active.offsetTop - 100)
    }
  }, [activePage, selected, mobileRead, filters])

  function downloadIndex() {
    // Only public metadata. Search terms may contain the locally opened book.
    const ids = new Set(matches.map(a => a.id))
    const data = {
      dataset: 'bobbie-short-catalog', source: 'Bobbie Short, The de facto Sasquatch',
      source_snapshot: metadata.source_snapshot, catalog_sha256: metadata.catalog_sha256,
      accounts: index.accounts.filter(a => ids.has(a.id)),
    }
    const link = document.createElement('a')
    link.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }))
    link.download = 'bobbie-short-catalog-' + metadata.source_snapshot + '.json'
    link.click()
    setTimeout(() => URL.revokeObjectURL(link.href), 10000)
  }

  return <section className="bs-catalog">
    <div className="bs-intro">
      <div className="bs-books" aria-hidden="true"><span>I</span><span>II</span></div>
      <div>
        <h1>Bobbie Short</h1>
        <p>Explore {count(metadata.total)} accounts across {count(metadata.source_pages)} pages of <cite>The de facto Sasquatch</cite> in book order.
          {' '}Some are retellings, and one account can describe several events.</p>
      </div>
    </div>
    <div className="bs-lookup" role="search">
      <label><LuSearch aria-hidden/><input aria-label="Search Bobbie Short accounts" type="search"
        placeholder={book ? 'Search text, title, place or date' : 'Search title, place or date'}
        value={filters.query} onChange={event => filter({ query: event.target.value })}/></label>
      <select aria-label="Book part" value={filters.part} onChange={event => filter({ part: event.target.value })}>
        <option value="">Both parts</option><option value="1">Part 1</option><option value="2">Part 2</option>
      </select>
      <select aria-label="Account type" value={filters.type} onChange={event => filter({ type: event.target.value })}>
        <option value="">All account types</option>
        {types.map(type => <option key={type} value={type}>{label(type)}</option>)}
      </select>
      <select aria-label="Account details" value={filters.facet} onChange={event => filter({ facet: event.target.value })}>
        <option value="">All accounts</option><option value="linked">Known retellings</option>
        <option value="place">Named place</option><option value="year">Year or range</option>
      </select>
    </div>
    {id && !byId.has(id) && <p role="status">That account link is unavailable. Showing the first matching entry.</p>}
    {!loadingBook && !book && <LocalCopy index={index} setBook={setBook}/>}
    {!matches.length ? <div className="bs-empty" role="status">No matching accounts.
      <button className="bs-text" onClick={() => filter(empty)}>Clear filters</button></div> :
      <div className="bs-desk" ref={panel} data-reading={mobileRead}>
        <div className="bs-list">
          <div className="bs-bar">
            <span role="status">{count(matches.length)} {matches.length === 1 ? 'account' : 'accounts'}</span>
            {filtered && <button className="bs-text" onClick={() => filter(empty)}>Clear filters</button>}
          </div>
          <div ref={list} className="bs-results">
            {matches.slice(start, start + batch).map(a =>
              <button key={a.id} aria-current={a === selected || undefined} onClick={() => choose(a.id)}>
                <small>{pageRef(a)} · {label(a.type)}</small>
                {a.title}
              </button>)}
          </div>
          <div className="bs-bar">
            <button disabled={!activePage} aria-label="Previous results"
              onClick={() => setParams({ account: matches[start - batch].id }, { replace: true })}><LuArrowLeft/></button>
            {count(start + 1)}–{count(Math.min(start + batch, matches.length))} of {count(matches.length)}
            <button disabled={activePage === last} aria-label="Next results"
              onClick={() => setParams({ account: matches[start + batch].id }, { replace: true })}><LuArrowRight/></button>
          </div>
        </div>
        <div className="bs-right">
          <div className="bs-bar">
            <button className="bs-back" onClick={() => setMobileRead(false)}><LuArrowLeft/> Index</button>
            <span className="bs-label"><LuBookOpen/> {pageRef(selected)}</span>
            <div>
              <button aria-label="Previous account" disabled={current === 0} onClick={() => choose(matches[current - 1].id)}><LuChevronLeft/></button>
              <button aria-label="Next account" disabled={current === matches.length - 1} onClick={() => choose(matches[current + 1].id)}><LuChevronRight/></button>
            </div>
          </div>
          <Reader key={selected.id} account={selected} full={book?.get(selected.id)} loading={loadingBook}
            byId={byId} choose={choose}/>
        </div>
      </div>}
    {matches.length > 0 && <div className="bs-export">
      <button className="bs-text" onClick={downloadIndex}>
        <LuDownload/> Download {filtered ? 'results' : 'catalog'} (JSON)
      </button>
      <span>{count(matches.length)} {matches.length === 1 ? 'entry' : 'entries'} with page references. Book text is excluded.</span>
    </div>}
  </section>
}

function LocalCopy({ index, setBook }) {
  const [invalid, setInvalid] = useState(false)
  const picker = useRef(null)
  async function open(event) {
    const file = event.target.files[0]
    if (!file) return
    event.target.value = ''
    try { setBook(await readLocalBook(index, file)) }
    catch { setInvalid(true) }
  }
  return <div className="bs-local">
    <p>Showing catalog entries. Open <strong>{filename}</strong> to read the full text in this tab. Your file stays on your device.</p>
    <input type="file" accept=".json,application/json" ref={picker} onChange={open} hidden/>
    <button className="bs-text" onClick={() => picker.current.click()}><LuFileUp/> Open local copy</button>
    {invalid && <p role="alert">Couldn’t verify the file. Choose the reviewed JSON dated {index.metadata.source_snapshot}.</p>}
  </div>
}

function Reader({ account: a, full, loading, byId, choose }) {
  const [copied, setCopied] = useState('')
  async function copyLink() {
    const url = new URL(location.href)
    url.searchParams.set('account', a.id)
    try { await navigator.clipboard.writeText(url.href); setCopied('Link copied') }
    catch { setCopied(url.href) }
  }
  const connections = [...a.retellings.map(id => ({ id, relationship: 'same_account_retelling' })), ...a.related]
  return <article className="bs-reader" tabIndex={0} aria-label={a.title}>
    <p className="bs-label">{label(a.type)} · {a.scope === 'single' ? 'Single event' :
      a.scope === 'multiple' ? 'Multiple events' : 'Uncertain scope'}</p>
    <h2>{a.title}</h2>
    <dl>
      <dt>When</dt><dd>{a.date.text || 'Date unknown'}{a.date.qualifier && <small>{a.date.qualifier}</small>}</dd>
      <dt>Where</dt><dd>{a.place || 'Location unknown'}</dd>
    </dl>
    {loading && <p role="status">Loading local text…</p>}
    {full && <div className="bs-prose">
      {a.transcribed && <small>Manual transcription of image text</small>}
      {full.narrative.split(/\n{2,}/).map((paragraph, i) => <p key={i}>{paragraph}</p>)}
    </div>}
    {!!full?.notes.length && <aside><h3>Review notes</h3>{full.notes.map((note, i) => <p key={i}>{note}</p>)}</aside>}
    {!!connections.length && <aside><h3>Related accounts</h3>
      {connections.map(({ id, relationship }) => <button className="bs-related" key={id} onClick={() => choose(id, true)}>
        <span><small>{label(relationship)} · {pageRef(byId.get(id))}</small>{byId.get(id).title}</span>
        <LuArrowRight/>
      </button>)}
    </aside>}
    <footer>
      <div>Bobbie Short, <cite>The de facto Sasquatch</cite> · {pageRef(a)} (PDF)
        <small>{a.id}</small>
      </div>
      <button className="bs-text" onClick={copyLink}>
        {copied === 'Link copied' ? <><LuCheck/> Link copied</> : <><LuLink2/> Copy link</>}
      </button>
      {copied && copied !== 'Link copied' && <input aria-label="Account link" value={copied} readOnly onFocus={event => event.target.select()}/>}
    </footer>
  </article>
}
