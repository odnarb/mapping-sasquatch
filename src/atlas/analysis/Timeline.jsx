import { useMemo, useRef, useState } from 'react'
import { LuChartNoAxesColumn, LuChevronDown, LuChevronUp } from 'react-icons/lu'
import { countLabel, reportCount } from '../model'
import { brushBounds, yearHistogram } from './metrics'
import './timeline.css'

const rangeText = ([first, last]) => first === last ? String(first) : first + '–' + last

export default function Timeline({ reports, range, onChange, collapsed, onToggle }) {
  const { bars, max, unknown } = useMemo(() => yearHistogram(reports, range), [reports, range])
  const gesture = useRef(null)
  const [draft, setDraft] = useState(null)
  const [hover, setHover] = useState(null)
  const last = bars.length - 1
  const selected = draft || range
  const [start, end] = selected || [bars[0].start, bars[last].end]
  const index = year => Math.max(0, year - bars[0].end)
  const percentage = i => (100 * i / bars.length) + '%'
  const label = selected ? rangeText(selected) : 'All years'
  const hint = unknown
    ? `${countLabel(unknown)} ${selected ? 'undated excluded' : 'without a year'}`
    : 'All years known'
  const current = hover === null ? null : bars[hover]

  // Keep brush previews local so the marker index is rebuilt just once on release.
  function pointerIndex(event) {
    const rect = event.currentTarget.getBoundingClientRect()
    return Math.max(0, Math.min(last, Math.floor((event.clientX - rect.left) * bars.length / rect.width)))
  }
  function begin(event) {
    if (event.button !== 0 || !event.isPrimary) return
    const target = event.currentTarget
    const hit = pointerIndex(event)
    const left = index(start)
    const right = index(end)
    const tolerance = 8 * bars.length / target.getBoundingClientRect().width
    let anchor = hit
    if (Math.min(Math.abs(hit - left), Math.abs(hit - right)) <= tolerance) {
      anchor = Math.abs(hit - left) < Math.abs(hit - right) ? right : left
    }
    target.setPointerCapture(event.pointerId)
    gesture.current = { anchor, hit, id: event.pointerId }
    setHover(null)
    setDraft(brushBounds(bars, anchor, hit))
  }
  function move(event) {
    const hit = pointerIndex(event)
    if (gesture.current?.id === event.pointerId) {
      setDraft(brushBounds(bars, gesture.current.anchor, hit))
    } else if (!gesture.current && event.pointerType !== 'touch') {
      setHover(hit)
    }
  }
  function cancel() {
    gesture.current = null
    setDraft(null)
    setHover(null)
  }
  function finish(event) {
    if (gesture.current?.id !== event.pointerId) return
    const hit = pointerIndex(event)
    const anchor = hit === gesture.current.hit ? hit : gesture.current.anchor
    onChange(brushBounds(bars, anchor, hit))
    cancel()
  }

  return <section className="pt-timeline" data-collapsed={collapsed} aria-label="Encounter timeline">
    <div className="pt-header">
      <button type="button" onClick={onToggle} aria-expanded={!collapsed}
        aria-label={`${collapsed ? 'Show' : 'Hide'} timeline, ${label}`}>
        <LuChartNoAxesColumn/> {label} {collapsed ? <LuChevronUp/> : <LuChevronDown/>}
      </button>
      {!collapsed && <>
        <span className="pt-info" title={selected ? 'Reports without a single year are excluded from the selection.' : 'All years includes reports without a single year.'}>
          {current ? `${rangeText([current.start, current.end])} · ${reportCount(current.count)}` : hint}
        </span>
        <button className="pt-recent" type="button" onClick={() => onChange([bars[last].end - 9, bars[last].end])}>Last 10 years</button>
        <button type="button" onClick={() => onChange(null)} disabled={!range} aria-label="Show all years including unknown dates">Reset</button>
      </>}
    </div>
    {!collapsed && <>
      <div className="pt-track" onPointerDown={begin} onPointerMove={move}
        onPointerUp={finish} onPointerCancel={cancel} onLostPointerCapture={cancel}
        onPointerLeave={() => setHover(null)}>
        <div className="pt-brush" style={{ left: percentage(index(start)), width: percentage(index(end) - index(start) + 1) }}/>
        <svg aria-hidden="true" width="100%" height="100%" viewBox={`0 0 ${bars.length * 10} 100`} preserveAspectRatio="none">
          {bars.map(({ start: from, end: to, count }, i) => {
            const height = count ? Math.max(6, count * 96 / max) : 0
            return <rect key={to} x={i * 10 + .8} y={100 - height} width="8.4" height={height}
              data-in={to >= start && from <= end} data-hover={i === hover}/>
          })}
        </svg>
        <input type="range" aria-label="First encounter year" min={bars[0].start} max={end}
          value={start} onChange={event => onChange([Number(event.target.value), end])}/>
        <input type="range" aria-label="Last encounter year" min={start} max={bars[last].end}
          value={end} onChange={event => onChange([start, Number(event.target.value)])}/>
      </div>
      <div className="pt-years" aria-hidden="true">
        <span>&lt;1940</span>
        {[1960, 1980, 2000, 2020].map(year => <span key={year}
          style={{ left: percentage(index(year) + .5) }}>{year}</span>)}
      </div>
    </>}
  </section>
}
