import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router'
import {
  LuBookOpen, LuChevronDown, LuChevronUp, LuList, LuSearch, LuSlidersHorizontal, LuX,
} from 'react-icons/lu'
import Navigation from './Navigation'
import { Panel } from './Panels'
import ProjectPage from './ProjectPage'
import { ActiveFilters, FilterButton, RegionHeading, Search } from './Controls'
import { ReportDetail, ReportList } from './ReportList'
import { defaults, filterIndex, peninsula, reportCount, withinRange } from './model'
import { useBookmarks, useIndex, useReport } from './useArchive'
import { artwork } from './artwork'
import MapView from './map/MapView'
import { matchesBucket } from './analysis/metrics'
import Timeline from './analysis/Timeline'
import './atlas.css'

const Patterns = lazy(() => import('./analysis/Patterns'))
const FieldNotes = lazy(() => import('./notes/FieldNotes'))
const pages = {
  '/sources': lazy(() => import('../pages/Sources')),
  '/bobbie-short': lazy(() => import('./library/Bobbie')),
  '/about': lazy(() => import('../pages/About')),
  '/donate': lazy(() => import('../pages/Donate')),
  '/submit-report': lazy(() => import('../pages/Report')),
}
const NoPage = lazy(() => import('../pages/NoPage'))
const modes = { '/': 'atlas', '/patterns': 'patterns', '/field-notes': 'notes' }
const empty = []

// Keep the map and its navigation history alive under every workspace.
export default function AtlasApp() {
  const { pathname } = useLocation()
  const path = pathname.replace(/\/+$/, '') || '/'
  const mode = Object.hasOwn(modes, path) ? modes[path] : 'page'
  const Page = Object.hasOwn(pages, path) ? pages[path] : NoPage
  const bookmarks = useBookmarks()
  const reportDraft = useRef(null)
  const [panel, setPanel] = useState('')
  const needsIndex = mode !== 'page' || path === '/sources' || panel === 'saved' || panel === 'guide'
  const archive = useIndex(needsIndex)
  const section = path === '/sources' || path === '/bobbie-short' ? 'sources' : mode
  const close = () => setPanel('')
  return <div className={`atlas-app ${mode}`}>
    <Navigation mode={section} saved={bookmarks.saved} open={setPanel}/>
    <main className="atlas-body">
      {archive.data ? <Workspace mode={mode} archive={archive.data} bookmarks={bookmarks}
        panel={panel} setPanel={setPanel}/> : mode !== 'page' &&
        <div className="ar-message" role="status">
          {archive.error || 'Opening the atlas…'}
          {archive.error && <button className="ar-link" onClick={archive.retry}>Try again</button>}
        </div>}
      {!archive.data && panel && <Panel type={panel} close={close} bookmarks={bookmarks}
        open={setPanel} error={archive.error} retry={archive.retry}/>}
      {mode === 'page' && <ProjectPage key={path} path={path}>
        <Suspense fallback={<p role="status">Opening page…</p>}>
          <Page archive={archive} draftBuffer={path === '/submit-report' ? reportDraft : undefined}/>
        </Suspense>
      </ProjectPage>}
    </main>
  </div>
}

function Workspace({ mode, archive, bookmarks, panel, setPanel }) {
  const navigate = useNavigate()
  const { saved, toggleSave } = bookmarks
  const { all, names, byId, metadata } = archive
  const [filters, setFilters] = useState(defaults)
  const [range, setRange] = useState(null)
  const [axis, setAxis] = useState('Month')
  const [bucket, setBucket] = useState('')
  const [showOthers, setShowOthers] = useState(true)
  const [command, setCommand] = useState(null)
  const [collapsed, setCollapsed] = useState(() => window.matchMedia('(max-width: 760px)').matches)
  const [group, setGroup] = useState(null)
  const [mobile, setMobile] = useState('')
  const [selection, setSelection] = useState(null)
  const [autoRead, setAutoRead] = useState(false)
  const pattern = mode === 'patterns'
  const visible = pattern || mode === 'atlas'
  const [mapOpened, setMapOpened] = useState(visible)
  // A direct link to the reader or About page should not start a Google map load.
  useEffect(() => { if (visible) setMapOpened(true) }, [visible])

  // Saving outside "saved only" must not invalidate the spatial index.
  const savedFilter = filters.savedOnly ? saved : null
  const subset = useMemo(() => filterIndex(all, filters, savedFilter), [all, filters, savedFilter])
  const beforeBucket = useMemo(() => withinRange(subset, range), [subset, range])
  const inBucket = useCallback(r => matchesBucket(r, axis, bucket), [axis, bucket])
  const beforeRange = useMemo(() => bucket ? subset.filter(inBucket) : subset, [bucket, subset, inBucket])
  const matches = useMemo(() => withinRange(beforeRange, range), [beforeRange, range])
  const context = useMemo(() => showOthers && bucket && pattern ? beforeBucket.filter(r => !inBucket(r)) : empty,
    [pattern, beforeBucket, showOthers, bucket, inBucket])
  const rows = useMemo(() => {
    if (!group) return matches
    const ids = new Set(group)
    return matches.filter(r => ids.has(r.id))
  }, [matches, group])
  const detail = useReport(selection && matches.includes(byId.get(selection)) ? byId.get(selection) : null)
  const { selected } = detail

  const onGroup = useCallback(ids => {
    setGroup(ids)
    if (ids) {
      setSelection(null)
      setMobile('')
    }
  }, [])
  const select = useCallback(id => {
    setAutoRead(false)
    setSelection(id)
    if (id) setMobile('detail')
  }, [])
  const notesSelect = useCallback(id => {
    select(id)
    if (group && !group.includes(id)) {
      setGroup(null)
      setCommand({ type: 'clear' })
    }
  }, [select, group])
  const selectPin = useCallback(id => {
    select(id)
    if (!id) setMobile('')
  }, [select])
  const openRow = id => {
    select(id)
    if (byId.get(id)?.position) setCommand({ type: 'focus', id })
    if (pattern) navigate('/')
  }
  const locate = id => {
    openRow(id)
    navigate('/')
    setMobile('')
  }
  const read = () => { setAutoRead(true); navigate('/field-notes') }
  const clearGroup = () => {
    setGroup(null)
    setCommand({ type: 'clear' })
  }
  const resetSelection = useCallback((fit = false) => {
    setSelection(null)
    setGroup(null)
    setCommand({ type: fit ? 'fit' : 'clear' })
  }, [])
  const update = useCallback(patch => {
    setFilters(f => ({ ...f, ...patch }))
    resetSelection('region' in patch || 'search' in patch || 'county' in patch)
  }, [resetSelection])
  const onRegion = useCallback(code => {
    if (!names.has(code)) return
    update({ region: code === filters.region ? '' : code, county: '' })
  }, [filters.region, names, update])
  const search = useCallback(value => update({ search: value }), [update])
  const years = useCallback(value => { setRange(value); resetSelection() }, [resetSelection])
  const changeBucket = useCallback((nextAxis, value) => {
    setAxis(nextAxis)
    setBucket(value)
    resetSelection()
  }, [resetSelection])
  function apply(next, nextYears = null, nextBucket = '') {
    setFilters(next)
    setRange(nextYears)
    setBucket(nextBucket)
    setPanel('')
    resetSelection(true)
    setMobile(next.points === 'unmapped' ? 'results' : '')
  }
  const clearFilters = () => apply(defaults)
  const chooseSaved = id => {
    if (!matches.includes(byId.get(id))) clearFilters()
    setPanel('')
    setGroup(null)
    openRow(id)
    if (!visible) navigate('/')
  }
  const example = id => {
    navigate('/')
    if (id === peninsula) {
      apply({ ...defaults, region: 'WA', county: peninsula })
    } else {
      clearFilters()
      setCommand(id === 'home' ? { type: 'home' } : { type: 'example', id })
    }
  }
  const region = names.get(filters.region) || 'North America'
  const active = [filters.region, filters.county, ...filters.classes, ...filters.seasons,
    filters.points, filters.savedOnly, range, bucket, pattern && filters.search].filter(Boolean).length
  const localGroup = !pattern && group ? rows : null
  const imageRegion = localGroup?.length && localGroup.every(r => r.region === localGroup[0].region)
    ? localGroup[0].region : filters.region
  const heading = <RegionHeading name={region} filters={filters} regions={metadata.regions}
    groupedRows={localGroup} update={update}/>
  const filterButton = <FilterButton open={setPanel} count={active}/>
  const chips = <ActiveFilters filters={filters} pattern={pattern} range={range} bucket={bucket}
    update={update} setYears={years} setBucket={value => changeBucket(axis, value)}/>

  return <>
    {(visible || mapOpened) && <div className={`ar-workspace${pattern ? ' is-pattern' : ''}${mobile ? ' is-open' : ''}`}
      inert={!visible} aria-hidden={!visible}>
      <div className="ar-map">
        <MapView mode={mode} reports={matches} context={context} selected={selected} onSelect={selectPin}
          onRegion={onRegion} region={filters.region} onGroup={onGroup} command={command} collapsed={collapsed}/>
        {!pattern && <>
          <div className="ar-mobile-tools">
            <button aria-label="Open search" onClick={() => { select(null); setMobile('search') }}><LuSearch/></button>
            <button aria-label="Open filters" data-active={active > 0} onClick={() => setPanel('filters')}><LuSlidersHorizontal/></button>
          </div>
          <div className="ar-time">
            <Timeline reports={beforeRange} range={range} onChange={years} collapsed={collapsed}
              onToggle={() => setCollapsed(previous => !previous)}/>
          </div>
        </>}
      </div>
      <aside className="ar-rail" aria-label={pattern ? 'Research workspace' : 'Report index'}>
        {!pattern && <button className="ar-handle" aria-expanded={!!mobile}
          onClick={() => setMobile(mobile ? '' : 'results')}>
          <LuList/>{selected ? `BFRO #${selected.id} · ${selected.date}` : reportCount(rows.length)}
          {mobile ? <LuChevronDown/> : <LuChevronUp/>}
        </button>}
        <div className="ar-scroll" inert={!pattern && !!selected}>
          {pattern ? <>
            <div className="ar-pattern-title">{heading}{filterButton}</div>
            {chips}
            <Suspense fallback={<div role="status">Loading charts…</div>}>
              <Patterns reports={beforeBucket} matches={matches} axis={axis} bucket={bucket}
                onChange={changeBucket} showOthers={showOthers} onShowOthers={setShowOthers}/>
            </Suspense>
            {selected && <div className="ar-match">
              <button onClick={read}><LuBookOpen/>Read #{selected.id} · {selected.date}</button>
              <button aria-label="Clear report selection" onClick={() => select(null)}><LuX/></button>
            </div>}
          </> : <>
            <img className="ar-art" alt="" src={artwork(imageRegion)}/>
            <div className="ar-hero">
              {heading}
              <div className="ar-searchbar">
                <Search value={filters.search} commit={search} focus={mobile === 'search' && visible}/>
                {filterButton}
              </div>
              {chips}
            </div>
          </>}
          <ReportList rows={pattern ? matches : rows} saved={saved} selected={selected} onPick={openRow}
            grouped={!pattern && !!group} clearGroup={clearGroup} clearFilters={clearFilters}/>
        </div>
        {!pattern && selected && <ReportDetail detail={detail} saved={saved} onSave={toggleSave}
          close={() => { select(null); setMobile('results') }} read={read} locate={() => locate(selected.id)}/>}
      </aside>
    </div>}
    {mode === 'notes' && <Suspense fallback={<div className="ar-message" role="status">Opening Field notes…</div>}>
      <FieldNotes reports={matches} allReports={all} selected={selected} onSelect={notesSelect} onMap={locate}
        saved={saved} onSave={toggleSave} autoRead={autoRead} loading={detail.loading}
        error={detail.error} retry={detail.retry}/>
    </Suspense>}
    {panel && <Panel type={panel} key={panel} close={() => setPanel('')} archive={archive} bookmarks={bookmarks}
      filters={filters} range={range} axis={axis} bucket={bucket} apply={apply} chooseSaved={chooseSaved}
      viewSaved={() => { apply({ ...defaults, savedOnly: true }); navigate('/') }} open={setPanel} example={example}/>}
  </>
}
