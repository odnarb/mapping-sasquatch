import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { LuArrowRight, LuArrowUpRight, LuBookOpen, LuChevronDown, LuMap, LuNotebookPen } from 'react-icons/lu'
import { countLabel, reportCount } from '../atlas/model'
import { useLocalReportCount } from '../atlas/local/useLocalReports'
import Watch from '../atlas/library/Watch'
import woods from '../atlas/art/hoh.png'
import peaks from '../atlas/art/ridge.png'
import coast from '../atlas/art/beach.png'

const formatDate = iso => new Date(iso + 'T00:00Z').toLocaleDateString('en-US',
  { timeZone: 'UTC', month: 'short', day: 'numeric', year: 'numeric' })

function Collection({ href, title, photo, icon, count, updated, action, children }) {
  return <section className="collection">
    <Link to={href} className="collection-main">
      <img src={photo} alt=""/>
      <div>
        <h2>{title}</h2>
        <div className="collection-facts">{icon}{count}<span>{updated}</span></div>
        <p>{children}</p>
      </div>
      <strong>{action} <LuArrowRight aria-hidden/></strong>
    </Link>
  </section>
}

function Sources({ archive }) {
  const local = useLocalReportCount()
  const [book, setBook] = useState()
  const map = archive.data?.metadata
  useEffect(() => {
    const controller = new AbortController()
    async function load() {
      try {
        const response = await fetch(import.meta.env.BASE_URL + 'bobbie-short/index.json', { signal: controller.signal })
        if (!response.ok) throw Error()
        const { metadata, accounts } = await response.json()
        if (!controller.signal.aborted) setBook(metadata?.total === accounts?.length ? metadata : null)
      } catch {
        if (!controller.signal.aborted) setBook(null)
      }
    }
    load()
    return () => controller.abort()
  }, [])
  return <article className="project-story">
    <header className="collection-intro">
      <h1>Source collections</h1>
      <p>Explore each collection on its own terms. Several accounts can describe the same event, so we keep their totals separate.</p>
    </header>
    <div className="collection-list">
      <Collection href="/bobbie-short" title="Bobbie Short" photo={woods} icon={<LuBookOpen/>}
        count={book ? countLabel(book.total) + ' accounts' : book === null ? 'Catalog unavailable' : 'Opening catalog…'}
        updated={book && 'Cataloged ' + formatDate(book.source_snapshot)} action="Browse books">
        Read <cite>The de facto Sasquatch</cite> in book order or search by place, year or account type. Follow page references and compare known retellings.
      </Collection>
      <Collection href="/" title="BFRO" photo={peaks} icon={<LuMap/>}
        count={map ? reportCount(map.total) : archive.error ? 'Index unavailable' : 'Opening index…'}
        updated={map && 'Updated ' + formatDate(map.source_snapshot)} action="Explore map">
        The Bigfoot Field Researchers Organization publishes reports and investigator follow-ups. This collection currently supplies Atlas, Patterns and Field notes.
      </Collection>
      <Collection href="/submit-report" title="My reports" photo={coast} icon={<LuNotebookPen/>}
        count={local === null ? 'Storage unavailable' : reportCount(local)}
        updated="This browser only" action={local ? 'View reports' : 'Record an encounter'}>
        Keep your own observations on this device and download a copy for independent analysis. Your entries stay out of the public collections.
      </Collection>
    </div>
    <Watch/>
    <section className="collection-guide">
      <details>
        <summary>What the map shows <LuChevronDown/></summary>
        {map && <p>Of {reportCount(map.total)}, {countLabel(map.with_points)} have usable points.
          The other {countLabel(map.total - map.with_points)} are still searchable. Most pins are approximate.</p>}
        <p>Select a numbered circle to zoom in. Pins at the same location spread out for selection. Density shows where reports are concentrated, which can reflect how often people report in that area.</p>
        <p className="collection-key">{['A', 'B', 'C'].map(c => <span key={c} className={'ar-class is-' + c}>{c}</span>)}
          These letters reproduce the BFRO classification for each report.</p>
        {map?.baseline_snapshot && <p>We updated the {formatDate(map.baseline_snapshot)} crawl using recent postings, changed listings and the live KMZ. We checked {map.refetched_reports} report pages and added {map.added_ids.length} records.</p>}
        <a href="https://www.bfro.net/GDB/" target="_blank" rel="noopener noreferrer" className="ar-link">Visit BFRO <LuArrowUpRight/></a>
      </details>
      <details>
        <summary>Why some accounts have no map pin <LuChevronDown/></summary>
        {book && <p>The two parts of Bobbie Short’s book span {countLabel(book.source_pages)} pages.
          Of {countLabel(book.total)} accounts, {countLabel(book.with_location)} name a place and {countLabel(book.with_year)} give a year or range.</p>}
        <p>A place name can cover a whole river valley. We retain the wording from the book and leave these accounts off the map. We also withhold pins when a report locates only a parking lot, an observer or a private property.</p>
        <Link className="ar-link" to="/bobbie-short?account=bs-p1-0011-005-00000">Read an example from Northern California <LuArrowRight/></Link>
      </details>
    </section>
  </article>
}

export default Sources
