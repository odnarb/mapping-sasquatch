import { useEffect, useState } from 'react'
import { LuArrowUpRight, LuChevronDown, LuNewspaper, LuRefreshCw } from 'react-icons/lu'
import { SiYoutube } from 'react-icons/si'
import { sources } from '../../../config/source-streams.json'

const local = import.meta.env.DEV && ['localhost', '127.0.0.1', '[::1]'].includes(location.hostname)
const feeds = sources.filter(s => s.enabled && s.transport === 'atom' &&
  (s.platform === 'youtube' || s.id === 'web_rmso')).sort((a, b) => a.name.localeCompare(b.name))
const date = new Intl.DateTimeFormat('en-US', { dateStyle: 'medium' })
const checked = new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })

// Render only public permalinks. Never treat feed HTML or descriptions as markup.
function permalink(source, item) {
  if (source.platform === 'youtube' && /^[\w-]{11}$/.test(item.id)) {
    return 'https://www.youtube.com/watch?v=' + item.id
  }
  if (source.id === 'web_rmso' && /^https:\/\/rmsobigfoot\.blogspot\.com\/\d{4}\/\d{2}\/[\w-]+\.html$/.test(item.url)) {
    return item.url
  }
}

async function readWindow(source, signal) {
  const root = import.meta.env.BASE_URL + 'data/ingest/' + source.id + '/'
  try {
    const [state, records] = await Promise.all(['state', 'records'].map(async part => {
      const response = await fetch(root + part + '.json', { signal, cache: 'no-store' })
      if (!response.ok) throw Error()
      return response.json()
    }))
    const last = Date.parse(state.last_success_at)
    if (source.id !== state.source_id || !Number.isFinite(last)) return null
    const items = records.filter(r => r.platform === source.platform && typeof r.title === 'string' &&
      Date.parse(r.expires_at) > Date.now() && Number.isFinite(Date.parse(r.published_at)) && permalink(source, r))
    return { last, items, failed: state.status !== 'success', gap: state.coverage?.possible_gap }
  } catch { return null }
}

function Feed({ source, snapshot }) {
  const youtube = source.platform === 'youtube'
  const url = youtube ? 'https://www.youtube.com/channel/' + source.channel_id : 'https://rmsobigfoot.blogspot.com/'
  const Icon = youtube ? SiYoutube : LuNewspaper
  const title = youtube ? source.name : 'RMSO blog'
  const count = snapshot?.items.length
  return <section className="watch-feed">
    <div className="watch-publisher">
      <Icon aria-hidden/>
      <div>
        <a href={url} target="_blank" rel="noopener noreferrer">{title} <LuArrowUpRight aria-hidden/></a>
        <small>{youtube ? '@' + source.handle : 'Rocky Mountain Sasquatch Organization'}
          {source.publisher_url && <> · <a href={source.publisher_url} target="_blank" rel="noopener noreferrer">Website</a></>}
        </small>
      </div>
    </div>
    {local && (snapshot ? <>
      <small>{snapshot.failed ? 'Last successful check' : 'Checked'} {checked.format(snapshot.last)}
        {snapshot.gap && ' · Possible gap'}</small>
      {count ? <details name="publisher">
        <summary>{count} {youtube ? 'videos' : 'posts'} <LuChevronDown aria-hidden/></summary>
        <ul>{snapshot.items.map(item => <li key={item.id}>
          <time dateTime={item.published_at}>{date.format(Date.parse(item.published_at))}</time>
          <a href={permalink(source, item)} target="_blank" rel="noopener noreferrer">{item.title} <LuArrowUpRight aria-hidden/></a>
        </li>)}</ul>
      </details> : <small>No current items</small>}
    </> : <small>{snapshot === null ? 'No local feed saved' : 'Reading feed…'}</small>)}
  </section>
}

export default function Watch() {
  const [snapshots, setSnapshots] = useState([])
  const [revision, reload] = useState(0)
  useEffect(() => {
    if (!local) return
    const controller = new AbortController()
    Promise.all(feeds.map(source => readWindow(source, controller.signal))).then(data => {
      if (!controller.signal.aborted) setSnapshots(data)
    })
    return () => controller.abort()
  }, [revision])
  return <section className="watch-list" aria-labelledby="watch-heading">
    <header>
      <h2 id="watch-heading">Publisher watch</h2>
      {local && <button className="ar-link" disabled={!snapshots.length}
        onClick={() => { setSnapshots([]); reload(n => n + 1) }}><LuRefreshCw/>Reload local feeds</button>}
    </header>
    <p>We follow these publishers for witness accounts. A story can appear in several places. Each lead needs review before it goes on the map.</p>
    {local && <small>Open a feed for recent links. Dates show when items were published. X feeds are off.</small>}
    {feeds.map((source, i) => <Feed key={source.id} source={source} snapshot={snapshots[i]}/>)}
  </section>
}
