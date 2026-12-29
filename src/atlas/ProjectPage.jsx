import { useEffect } from 'react'
import { Link } from 'react-router'
import { LuChevronRight } from 'react-icons/lu'
import './project.css'

const links = [
  ['/about', 'About'], ['/sources', 'Collections'], ['/submit-report', 'My reports'], ['/donate', 'Support'],
]

export default function ProjectPage({ path, children }) {
  const current = path === '/bobbie-short' ? '/sources' : path
  const title = path === '/bobbie-short' ? 'Bobbie Short' : links.find(([url]) => url === path)?.[1]
  useEffect(() => {
    document.title = `${title || 'Page not found'} · Mapping Sasquatch`
    return () => { document.title = 'Mapping Sasquatch' }
  }, [title])
  return <div className="ar-page">
    <div className="project-wrap">
      {path === '/bobbie-short' ?
        <nav className="project-nav crumbs" aria-label="Breadcrumb">
          <Link to="/sources">Collections</Link><LuChevronRight/><span aria-current="page">Bobbie Short</span>
        </nav> :
        <nav className="project-nav" aria-label="Project">
          {links.map(([url, name]) =>
            <Link key={url} to={url} aria-current={current === url ? 'page' : undefined}>{name}</Link>)}
        </nav>}
      <div className="project-body">{children}</div>
    </div>
  </div>
}
