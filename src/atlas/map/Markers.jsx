import { useLayoutEffect, useMemo, useRef } from 'react'
import { countLabel, reportCount } from '../model'
import { clamp } from './projection.mjs'
import { MAX_ZOOM } from './indexer.mjs'

function Footprint() {
  return <svg viewBox="0 0 30 38" fill="currentColor" aria-hidden="true">
    <g transform="rotate(13 15 19)">
      <path d="M5 15C6 9 23 7 25 13C27 18 21 23 21 28C21 37 11 37 10 30C10 24 4 20 5 15Z"/>
      <ellipse cx="21.8" cy="5.3" rx="3.6" ry="4.3"/><ellipse cx="14" cy="4.5" rx="2.7" ry="3.1"/>
      <ellipse cx="8.1" cy="6" rx="2.2" ry="2.5"/><circle cx="4" cy="9.6" r="1.8"/>
      <circle cx="1.8" cy="13.8" r="1.35"/>
    </g>
  </svg>
}

function labelFor(item, index) {
  if (item.kind === 'single') return `Open BFRO #${item.id} · ${index.members(item)[0].title}`
  if (item.kind === 'stack') return `Show ${reportCount(item.count)} at a shared location`
  return (index.expansion(item) > MAX_ZOOM ? 'Show overlapping reports' : 'Zoom to split') +
    ' · ' + reportCount(item.count)
}

const translate = (x, y) => `translate3d(${x}px,${y}px,0)`

function Marker({ item, index, projection, selected, group, onChoose, guide }) {
  const { kind, id, count } = item
  const single = kind === 'single'
  const label = useMemo(() => labelFor(item, index), [index, item])
  const related = useMemo(() => group && index.members(item).some(row => group.has(row.id)), [index, group, item])
  const active = useMemo(() => Boolean(selected && (single ? selected.id === id :
    index.members(item).some(row => row.id === selected.id))), [index, single, selected, item, id])
  const [x, y] = projection.point(item)
  const offscreen = x < 0 || x > projection.width || y < 0 || y > projection.height
  const size = single ? 28 : kind === 'stack' ? 36 :
    count >= 100 && projection.width < 360 ? 36 : count >= 400 ? 48 : count >= 100 ? 42 : count >= 25 ? 36 : 30
  const classes = ['am-marker', kind, active && 'is-selected', group && (related ? 'related' : 'outside'),
    guide && 'am-guide', count >= 100 && 'am-big'].filter(Boolean).join(' ')
  return <div className="am-node" data-point={item.key} style={{ transform: translate(x, y) }}>
    <button className={classes} style={{ '--am-size': size + 'px' }} aria-label={label}
      title={label} tabIndex={offscreen ? -1 : 0} onClick={() => onChoose(item)}>
      {single ? <Footprint/> : countLabel(count)}
    </button>
  </div>
}

function childrenMap(index, items) {
  const parents = new Map()
  for (const parent of items) {
    for (const child of index.children(parent)) parents.set(child.key, parent)
  }
  return parents
}

export function Markers({ camera, projection, index, selected, group, spread, onChoose, guide }) {
  const pins = useRef(null), previous = useRef(null)
  const level = Math.floor(camera.zoom + 1e-6)
  // Group identities depend only on zoom and filters. Query within a buffer so
  // just-offscreen parents can animate as their children enter the viewport.
  const items = useMemo(() => index.query(projection.bounds, level), [index, projection, level])
  useLayoutEffect(() => {
    const old = previous.current
    previous.current = { index, items, level }
    if (!old || old.index !== index || level === old.level || matchMedia('(prefers-reduced-motion: reduce)').matches) return
    const nodes = new Map([...pins.current.children].map(el => [el.dataset.point, el]))
    if (old.level < level) {
      const parents = childrenMap(index, old.items)
      for (const item of items) {
        const parent = parents.get(item.key)
        if (!parent) continue
        const [x, y] = projection.point(item), [u, v] = projection.point(parent)
        nodes.get(item.key).firstChild.animate([
          { translate: `${u - x}px ${v - y}px`, scale: 0.55, opacity: 0.3 },
          { translate: '0px 0px', scale: 1, opacity: 1 },
        ], { duration: 245, easing: 'ease-out' })
      }
    } else {
      // Animate copies into the restored parent. Only live controls receive input.
      const parents = childrenMap(index, items)
      for (const item of old.items) {
        const parent = parents.get(item.key)
        if (!parent) continue
        const [x, y] = projection.point(item), [u, v] = projection.point(parent)
        const dot = document.createElement('i')
        dot.className = 'am-fold'
        nodes.get(parent.key).append(dot)
        dot.animate([{ translate: `${x - u}px ${y - v}px` }, { translate: '0px 0px', opacity: 0 }],
          { duration: 155, easing: 'ease-out' }).onfinish = () => dot.remove()
      }
    }
  }, [index, items, level, projection])
  return <div className="am-overlay am-pins" ref={pins} inert={!!spread}>
    {items.map(item => <Marker key={item.key} item={item} index={index}
      projection={projection} selected={selected} group={group}
      guide={guide === item.key} onChoose={onChoose}/>)}
  </div>
}

export function Fan({ spread, projection, selected, onSelect, onClose, view }) {
  const [x, y] = projection.point(spread.item)
  const n = spread.rows.length
  const rx = Math.min(116, view.width / 2 - 58)
  const ry = Math.min(83, Math.max(45, (view.height - view.top - view.bottom) / 2 - 22))
  const placements = spread.rows.map((r, i) => {
    const t = 2 * Math.PI * i / n - (n === 2 ? 0 : Math.PI / 2)
    return {
      row: r,
      a: clamp(x + rx * Math.cos(t), 57, view.width - 57),
      b: clamp(y + ry * Math.sin(t), 28, view.height - 38),
    }
  })
  return <div className="am-overlay am-fan" role="group" aria-label={spread.item.kind === 'stack'
    ? 'Reports sharing one recorded location' : 'Reports with overlapping markers'}>
    <svg className="am-arms" width="100%" height="100%" aria-hidden="true">
      {placements.map(({ row, a, b }) =>
        <line key={row.id} x1={x} y1={y} x2={a} y2={b}/>)}
    </svg>
    {placements.map(({ row, a, b }) =>
      <button className="branch" key={row.id} style={{ left: a, top: b, '--dx': (x - a) + 'px', '--dy': (y - b) + 'px' }}
        title={row.title} aria-label={`BFRO #${row.id} · ${row.title}`}
        aria-pressed={selected?.id === row.id} onClick={() => onSelect(row.id)}>
        <Footprint/>#{row.id}
      </button>)}
    <button className="am-hub" style={{ left: x, top: y }}
      aria-label={`Collapse ${n} reports`} onClick={onClose}>{n}</button>
  </div>
}
