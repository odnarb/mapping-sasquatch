import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { LuChevronDown, LuMapPin, LuSearch, LuSlidersHorizontal, LuX } from 'react-icons/lu'
import { countLabel, peninsula } from './model'

export function Search({ value, commit, focus }) {
  const [input, setInput] = useState(value)
  const ref = useRef(null)
  useEffect(() => { setInput(value) }, [value])
  useEffect(() => {
    if (focus) ref.current.focus()
  }, [focus])
  useEffect(() => {
    if (input === value) return
    const timer = setTimeout(() => commit(input), 250)
    return () => clearTimeout(timer)
  }, [input, value, commit])
  return <div className="ar-search">
    <LuSearch/>
    <input ref={ref} aria-label="Search reports" value={input} placeholder="Place, title or ID"
      onChange={event => setInput(event.target.value)}
      onKeyDown={event => {
        if (event.key === 'Enter' && value !== input) commit(input)
        if (event.key === 'Escape') { setInput(''); commit('') }
      }}/>
    {!!input && <button aria-label="Clear search" onClick={() => { setInput(''); commit(''); ref.current.focus() }}><LuX/></button>}
  </div>
}

export function FilterButton({ count, open }) {
  return <button className="ar-outline ar-filters" onClick={() => open('filters')}>
    <LuSlidersHorizontal/>Filters{count > 0 && <b>{count}</b>}
  </button>
}

export function RegionSelect({ value, regions, change }) {
  return <select aria-label="Region" value={value} onChange={e => change(e.target.value)}>
    <option value="">All regions</option>
    {regions.map(({ code, label, count }) => <option value={code} key={code}>{label} ({countLabel(count)})</option>)}
  </select>
}

export function RegionHeading({ name, filters, regions, update, groupedRows }) {
  const first = groupedRows?.[0]
  const oneRegion = first && groupedRows.every(r => r.region === first.region)
  const oneCounty = oneRegion && first.county && groupedRows.every(r => r.county === first.county)
  const heading = oneRegion ? (oneCounty ? first.county : first.state) : filters.county || name
  const subtitle = oneCounty ? first.state : filters.region ? (filters.county ? name : 'Change region') : 'All regions'
  return <div className="ar-heading">
    <h1>{heading}</h1>
    <label className="ar-region">
      <LuMapPin/> {subtitle}{filters.county === peninsula && !oneRegion ? ' · 4 counties' : ''} <LuChevronDown/>
      <RegionSelect regions={regions} value={filters.region} change={region => update({ region, county: '' })}/>
    </label>
    <Link className="ar-collection" to="/sources" aria-label="Map source: BFRO. Browse all sources">BFRO</Link>
  </div>
}

export function ActiveFilters({ filters, range, bucket, update, setYears, setBucket, pattern }) {
  const remove = (title, handler, key = title) => <button key={key} onClick={handler} aria-label={`Remove ${title}`}>{title}<LuX/></button>
  const multi = field => filters[field].map(v => remove(field === 'classes' ? 'Class ' + v : v,
    () => update({ [field]: filters[field].filter(item => item !== v) })))
  return <div className="ar-active">
    {pattern && filters.search && remove(filters.search, () => update({ search: '' }), 'search')}
    {filters.region && remove(filters.region.replace('CA-', ''), () => update({ region: '', county: '' }))}
    {filters.county && remove(filters.county === peninsula ? '4 counties' : filters.county, () => update({ county: '' }))}
    {multi('classes')}
    {multi('seasons')}
    {filters.points && remove(filters.points === 'mapped' ? 'Mapped' : 'List only', () => update({ points: '' }))}
    {filters.savedOnly && remove('Saved', () => update({ savedOnly: false }))}
    {range && remove(range.join('–'), () => setYears(null))}
    {bucket && remove(bucket, () => setBucket(''), 'analysis')}
  </div>
}
