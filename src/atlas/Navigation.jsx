import { Link, NavLink } from 'react-router'
import { LuBookmark, LuBookOpen, LuChartNoAxesColumn, LuLibraryBig, LuMap, LuMenu, LuSquarePen } from 'react-icons/lu'

const tabs = [
  ['atlas', '/', 'Atlas', <LuMap key="map"/>],
  ['patterns', '/patterns', 'Patterns', <LuChartNoAxesColumn key="chart"/>],
  ['notes', '/field-notes', 'Field notes', <LuBookOpen key="book"/>],
  ['sources', '/sources', 'Sources', <LuLibraryBig key="library"/>],
]

export default function Navigation({ mode, saved, open }) {
  return <header className="atlas-nav">
    <Link to="/" className="atlas-brand" aria-label="Mapping Sasquatch home">
      <svg viewBox="0 0 30 38" aria-hidden="true" fill="currentColor">
        <g transform="rotate(13 15 19)">
          <path d="M5 15C6 9 23 7 25 13C27 18 21 23 21 28C21 37 11 37 10 30C10 24 4 20 5 15Z"/>
          <ellipse cx="21.8" cy="5.3" rx="3.6" ry="4.3"/><ellipse cx="14" cy="4.5" rx="2.7" ry="3.1"/>
          <ellipse cx="8.1" cy="6" rx="2.2" ry="2.5"/><circle cx="4" cy="9.6" r="1.8"/>
          <circle cx="1.8" cy="13.8" r="1.35"/>
        </g>
      </svg>
      Mapping Sasquatch
    </Link>
    <nav aria-label="Workspace">
      {tabs.map(([key, path, label, icon]) =>
        <Link key={key} to={path} aria-current={mode === key ? 'page' : undefined}>{icon}{label}</Link>)}
    </nav>
    <div className="atlas-tools">
      <button aria-label={`Saved reports (${saved.size})`} onClick={() => open('saved')}>
        <LuBookmark fill={saved.size ? 'currentColor' : 'none'} /><span>Saved</span>{saved.size > 0 && <b>{saved.size}</b>}
      </button>
      <NavLink to="/submit-report" aria-label="Record an encounter" title="Record an encounter"><LuSquarePen/><span>Record</span></NavLink>
      <button aria-label="Menu" onClick={() => open('menu')}><LuMenu/></button>
    </div>
  </header>
}
