import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { APIProvider } from '@vis.gl/react-google-maps'
import { LuArrowLeft, LuFocus, LuLayers, LuMapPin, LuMap, LuMinus, LuMountain, LuPlus, LuSatellite } from 'react-icons/lu'
import { createIndex, MAX_ZOOM } from './indexer.mjs'
import { centerOn, clamp, frame, home, screen } from './projection.mjs'
import { mapsKey, useCamera } from './useCamera'
import { Density, Patterns, StateLayer } from './Layers'
import { Fan, Markers } from './Markers'
import { countLabel, reportCount } from '../model'
import './map.css'

const globe = [-180, -90, 180, 90]
const pointsOf = rows => rows.filter(r => r.position).map(r => r.position)
const spreadFor = (item, rows) => ({ item, rows: [...rows].sort((a, b) => a.id - b.id) })

// Follow the hierarchy, skipping zoom levels at which nothing splits. A
// list selection may belong to a remote branch of the current map.
function locate(index, id, limit) {
  let level = 0, pool = index.query(globe, 0)
  while (pool.length) {
    const item = pool.find(p => index.members(p).some(row => row.id === id))
    if (!item) return null
    const next = index.expansion(item)
    if (!next || next > limit) return { item, level }
    level = next
    pool = index.children(item)
  }
}

function MapButton({ label, children, ...props }) {
  return <button title={label} aria-label={label} {...props}>{children}</button>
}

export default function MapView({
  mode, reports, context, selected, onSelect, onGroup, onRegion, region, command, collapsed,
}) {
  const patterns = mode === 'patterns'
  const [basemap, setBasemap] = useState('roadmap')
  const [states, setStates] = useState(false)
  const [density, setDensity] = useState(false)
  const [spread, setSpread] = useState(null)
  const [guide, setGuide] = useState('')
  const [group, setGroup] = useState(null)
  const [trail, setTrail] = useState([])
  const [message, setMessage] = useState('')
  const previousCommand = useRef(null)
  const host = useRef(null), interact = useRef(null), start = useRef(null)
  const dismiss = useCallback(() => setSpread(null), [])
  const { camera, view, source, driver, fly, interrupt, googleReady, fallback } =
    useCamera(host, patterns, collapsed, dismiss)
  const projection = useMemo(() => view && camera && screen(view, camera), [view, camera])
  const index = useMemo(() => createIndex(reports), [reports])
  const active = Boolean(driver && projection)
  const groupSet = useMemo(() => group && new Set(group), [group])
  const mapType = patterns ? 'dark' : basemap
  const liveGoogle = source === 'google'

  useEffect(() => { driver?.type(mapType) }, [driver, mapType])
  useEffect(() => { driver?.boundaries?.(selected?.boundary_rings) }, [driver, selected?.boundary_rings])
  const stateError = useCallback(() => {
    setStates(false)
    setMessage('State borders unavailable. Use the region filter.')
  }, [])

  const scope = useCallback(ids => {
    setGroup(ids)
    onGroup(ids)
  }, [onGroup])

  // Changes of selection or filters alone never move the camera. Each new
  // command object is handled once, including commands issued before map load.
  useEffect(() => {
    if (!active || !command || command === previousCommand.current) return
    previousCommand.current = command
    interrupt()
    setGuide('')
    setMessage('')
    const example = command.type === 'example'
    if (command.type !== 'focus' || (group && !group.includes(command.id))) {
      setTrail([])
      scope(null)
    }
    if (command.type === 'home') {
      setStates(false)
      setDensity(false)
      setBasemap('roadmap')
      fly(home(view))
    }
    if (command.type === 'fit') {
      const points = pointsOf(reports)
      if (points.length) fly(frame(points, view))
    }
    if (command.type !== 'focus' && !example) return
    setDensity(false)
    const ozette = example && command.id === 65667
    const result = locate(index, command.id, ozette ? 9 : MAX_ZOOM)
    if (!result) return
    const { item, level } = result
    const rows = index.members(item)
    if (example) {
      setTrail([{ camera, group: null, guide: '' }])
      scope(rows.map(r => r.id))
      if (ozette) setGuide(item.key)
    }
    const zoom = ozette ? 9.15 : example ? 12 : Math.max(level, camera.zoom, 9)
    fly(centerOn(item, zoom, view), () => {
      if (rows.length > 1 && !ozette) setSpread(spreadFor(item, rows))
    })
  }, [command, active, camera, fly, group, index, interrupt, reports, scope, view])

  function back() {
    const target = trail.at(-1)
    onSelect(null)
    if (!target) { dismiss(); return }
    interrupt()
    setDensity(false)
    setTrail(trail.slice(0, -1))
    setGuide(target.guide)
    scope(target.group)
    setMessage('Returned to previous map view')
    fly(target.camera)
  }

  function choose(item) {
    if (item.kind === 'single') {
      if (groupSet && !groupSet.has(item.id)) scope(null)
      onSelect(item.id)
      return
    }
    interrupt()
    const rows = index.members(item)
    const zoom = index.expansion(item)
    setTrail(history => [...history.slice(-34), { camera, group, guide }])
    setGuide('')
    scope(rows.map(row => row.id))
    if (zoom && zoom <= MAX_ZOOM) {
      const children = index.children(item)
      const target = frame(children, view, zoom)
      fly({ ...target, zoom: Math.min(MAX_ZOOM, zoom + 0.23) })
      setMessage(`${reportCount(item.count)} in this group. Split into ${children.length} map markers.`)
    } else {
      fly(centerOn(item, camera.zoom, view), () => setSpread(spreadFor(item, rows)))
      setMessage(reportCount(rows.length) + (item.kind === 'stack'
        ? ' share this recorded location.' : ' overlap here. Choose a report number.'))
    }
  }

  function fit() {
    const rows = groupSet ? reports.filter(r => groupSet.has(r.id)) : reports
    const points = pointsOf(rows)
    if (!points.length) return
    interrupt()
    fly(frame(points, view))
  }

  function zoom(delta) {
    interrupt()
    fly({ ...camera, zoom: clamp(Math.floor(camera.zoom + 0.001) + delta, 2, MAX_ZOOM) })
  }

  function hitTest(event) {
    const from = start.current
    start.current = null
    if (!interact.current || !from || !event.isPrimary ||
        Math.hypot(event.clientX - from.x, event.clientY - from.y) > 6) return
    if (event.target.closest('button,a')) return
    const rect = host.current.getBoundingClientRect()
    const result = interact.current(event.clientX - rect.left, event.clientY - rect.top)
    if (result) {
      if (patterns) {
        if (groupSet && !groupSet.has(result)) scope(null)
        onSelect(result)
      }
      else if (states) onRegion(result)
    }
  }

  return <section className={`atlas-map${patterns ? ' am-dark' : ''}`} aria-label="Approximate report locations"
    onKeyDown={event => {
      if (event.key === 'Escape' && !patterns && (spread || trail.length)) back()
    }}>
    {mapsKey && (source === 'loading' || liveGoogle) &&
      <APIProvider apiKey={mapsKey} onLoad={googleReady} onError={fallback}/>}
    <div className="am-surface" ref={host}
      onPointerDownCapture={e => { start.current = e.isPrimary ? { x: e.clientX, y: e.clientY } : null }}
      onPointerUpCapture={hitTest} onPointerCancelCapture={() => { start.current = null }}/>
    {active && <>
      {states && !patterns && <StateLayer {...{ projection, region, camera, interact }} onError={stateError}/>}
      {patterns ? <Patterns {...{ reports, context, selected, projection, interact }}/> :
        density ? <Density {...{ reports, projection }}/> :
          <Markers {...{ camera, projection, index, selected, spread, guide }}
            group={groupSet} onChoose={choose}/>}
      {!patterns && !density && spread &&
        <Fan {...{ spread, projection, selected, onSelect, view }} onClose={back}/>}
      <div className="am-bar">
        {!patterns && trail.length > 0 && <MapButton className="am-back" label="Back to previous map view" onClick={back}>
          <LuArrowLeft/><span>Back</span>
        </MapButton>}
        {patterns ? <div className="am-total"><i/>{countLabel(index.mappedCount)} mapped</div> :
          <div className="am-switch">
            <MapButton label="Reports" aria-pressed={!density} onClick={() => setDensity(false)}>
              <LuMapPin/><span>Reports</span>
            </MapButton>
            <MapButton label="Density" aria-pressed={density} onClick={() => {
              interrupt()
              setDensity(true)
              setMessage('Density shows relative concentration at this map scale.')
            }}>
              <LuLayers/><span>Density</span>
            </MapButton>
          </div>}
      </div>
      {!patterns && <div className="am-switch am-layers">
        <MapButton label="Select a state on the map" aria-pressed={states} onClick={() => setStates(!states)}>
          <LuMap/><span>States</span>
        </MapButton>
        {liveGoogle && <>
          <MapButton label="Terrain" aria-pressed={basemap === 'terrain'}
            onClick={() => setBasemap(basemap === 'terrain' ? 'roadmap' : 'terrain')}>
            <LuMountain/><span>Terrain</span>
          </MapButton>
          <MapButton label="Satellite" aria-pressed={basemap === 'satellite'}
            onClick={() => setBasemap(basemap === 'satellite' ? 'roadmap' : 'satellite')}>
            <LuSatellite/><span>Satellite</span>
          </MapButton>
        </>}
      </div>}
      <div className="am-zoom">
        <MapButton label="Zoom in" disabled={camera.zoom >= MAX_ZOOM - 0.01} onClick={() => zoom(1)}><LuPlus/></MapButton>
        <MapButton label="Zoom out" disabled={camera.zoom <= 2.01} onClick={() => zoom(-1)}><LuMinus/></MapButton>
        <MapButton label="Fit reports" disabled={!index.mappedCount} onClick={fit}><LuFocus/></MapButton>
      </div>
    </>}
    {source === 'outline' && <div className="am-credit">Outline map · Natural Earth</div>}
    {(!active || !index.mappedCount) && <div className="am-status" role="status">
      {source === 'error' ? 'Map unavailable. The report list is still available.' :
        !active ? 'Opening map…' : reports.length ? 'Matching reports have no map points' : 'No matching reports'}
    </div>}
    <div className="am-sr" aria-live="polite">{message}</div>
  </section>
}
