import { useEffect, useRef, useState } from 'react'
import { LuArrowLeft, LuArrowRight, LuBookOpen, LuCheck, LuHardDrive, LuPlus, LuSave } from 'react-icons/lu'
import forest from '../atlas/art/hoh.png'
import { prepareReport, ReportChanged } from '../atlas/local/reports'
import { saveWithMedia } from '../atlas/local/media'
import { refreshLocalReports, useLocalReports } from '../atlas/local/useLocalReports'
import { Story, Setting, Observations, FollowUp } from '../atlas/local/Prompts'
import { Attachments, Downloads } from '../atlas/local/Files'
import { Library, Review } from '../atlas/local/Review'
import { blank, entryFor, steps } from '../atlas/local/questions'
import '../atlas/local/reports.css'

const titles = ['Record an encounter', 'Set the scene', 'What did you notice?', 'Files & follow-up', 'Review your report']
const leads = [
  'Tell it in your own words first. The next steps are optional.',
  'Estimates are welcome. Leave out anything you don’t remember.',
  'Open any category to add details. Include things you noticed nearby, even if you’re unsure they were related.',
  'Add anything that helps document the encounter, including what happened afterward.',
  'Check your account and the details you chose. You can still change any section.',
]

const fresh = () => ({ draft: blank, editing: null, files: new Map(), step: 0 })

function Guide({ step, go, count, dirty, library, busy }) {
  return <aside className="lr-guide">
    <img src={forest} alt=""/>
    <nav aria-label="Encounter report steps">
      {steps.map((name, index) =>
        <button key={name} type="button" disabled={busy} aria-current={!library && step === index ? 'step' : undefined}
          onClick={() => go(index)}>
          <span>{index + 1}</span><strong>{name}</strong>
        </button>)}
    </nav>
    <button className="lr-shelf" disabled={busy} onClick={() => go(library ? step : 'library')}>
      {library ? <><LuPlus/>{dirty ? 'Resume report' : 'New report'}</> :
        <><LuBookOpen/>My reports <b>{count ?? '—'}</b></>}
    </button>
    <div className="lr-private"><LuHardDrive aria-hidden/>
      <small>Saved only in this browser. Anyone using this profile can read your reports. Download a backup before clearing site data.</small>
    </div>
  </aside>
}

export default function Report({ draftBuffer }) {
  const reports = useLocalReports()
  const [session, setSession] = useState(() => draftBuffer?.current ?? fresh())
  const { draft, editing, step, files } = session
  const [library, setLibrary] = useState(false)
  const [notice, setNotice] = useState('')
  const [highlight, setHighlight] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const heading = useRef(null)
  const text = useRef(null)
  const original = entryFor(editing)
  const dirty = JSON.stringify(draft) !== JSON.stringify(original)
  const last = step === steps.length - 1

  useEffect(() => {
    if (draftBuffer) draftBuffer.current = dirty || editing ? session : null
  }, [draftBuffer, dirty, editing, session])

  useEffect(() => {
    if (!dirty && !busy) return
    const warn = event => event.preventDefault()
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty, busy])

  const update = (patch, pending = files) => {
    setSession(current => ({ ...current, draft: { ...current.draft, ...patch }, files: pending }))
    setError('')
  }
  function focus(target = heading) {
    requestAnimationFrame(() => {
      target.current?.focus({ preventScroll: true })
      heading.current?.closest('.ar-page')?.scrollTo({ top: 0 })
    })
  }
  function go(next) {
    setLibrary(next === 'library')
    if (next !== 'library') setSession(state => ({ ...state, step: next }))
    setError('')
    setNotice('')
    focus()
  }
  function changeEntry(next) {
    if (dirty && !window.confirm('Discard unsaved changes to your current report?')) return
    setSession({ ...fresh(), editing: next, draft: entryFor(next) })
    go(next || !editing ? 0 : 'library')
  }
  function requireStory() {
    if (draft.account.trim()) return true
    go(0)
    setError('Describe the encounter in your own words before continuing.')
    focus(text)
    return false
  }
  async function persist(previous, replacement) {
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const { cleanupFailed } = await saveWithMedia(localStorage, previous, replacement, files)
      refreshLocalReports()
      if (replacement || previous?.id === editing?.id) {
        setSession(fresh())
        if (draftBuffer) draftBuffer.current = null
      }
      setHighlight(replacement?.id)
      setLibrary(true)
      setNotice(!replacement ? 'Report deleted from this browser.' :
        previous ? 'Changes saved in this browser.' : 'Report saved in this browser.')
      if (cleanupFailed) setError('Some removed files could not be cleared from browser storage.')
      focus()
    } catch (err) {
      setError(err instanceof ReportChanged ? err.message :
        !replacement ? 'Couldn’t delete the report. Check your browser’s storage settings.' :
          'Couldn’t save to this browser. Check available storage or remove a large file. You can download a draft below.')
      if (err.cleanupFailed) setError('The report could not be saved. Some files may remain in browser storage.')
      focus()
    } finally { setBusy(false) }
  }
  function advance(event) {
    event.preventDefault()
    if (busy || ((step === 0 || last) && !requireStory())) return
    if (!last) go(step + 1)
    else persist(editing, prepareReport(draft, editing))
  }

  const props = { row: draft, update }
  return <div className="local-reports">
    <Guide step={step} go={go} count={reports?.length} dirty={dirty || !!editing} library={library} busy={busy}/>
    <section className="lr-main" aria-busy={busy}>
      <div className="lr-mobile">
        {!library && <label>Step {step + 1} of {steps.length}
          <select aria-label="Jump to step" value={step} disabled={busy} onChange={e => go(Number(e.target.value))}>
            {steps.map((name, i) => <option key={name} value={i}>{name}</option>)}
          </select>
        </label>}
        <button className="ar-link" disabled={busy} onClick={() => go(library ? step : 'library')}>
          {library ? <><LuArrowLeft/>{dirty || editing ? 'Resume report' : 'New report'}</> :
            <><LuBookOpen/>My reports ({reports?.length ?? '—'})</>}
        </button>
      </div>
      <header className="lr-title">
        <h1 ref={heading} tabIndex={-1}>{library ? 'My reports' : editing && !step ? 'Edit your report' : titles[step]}</h1>
        <p>{library ? 'Your personal collection. These accounts stay separate from the map and public archives.' : leads[step]}</p>
      </header>
      {notice && <p className="lr-notice" role="status"><LuCheck/>{notice}</p>}
      {error && <p role="alert">{error}</p>}
      {library ? <Library reports={reports} edit={changeEntry} highlight={highlight} busy={busy}
        remove={report => persist(report, null)}/> :
        <form autoComplete="off" noValidate onSubmit={advance}>
          <fieldset disabled={busy} className="lr-sheet" key={step}>
            {step === 0 && <Story {...props} inputRef={text}/>}
            {step === 1 && <Setting {...props}/>}
            {step === 2 && <Observations {...props}/>}
            {step === 3 && <>
              <Attachments row={draft} files={files} change={(attachments, pending) => update({ attachments }, pending)}/>
              <FollowUp {...props}/>
            </>}
            {last && <Review row={draft} files={files} go={go}/>}
          </fieldset>
          <footer>
            {step > 0 && <button type="button" className="lr-back" disabled={busy} onClick={() => go(step - 1)}>
              <LuArrowLeft/>Back
            </button>}
            {(editing || dirty) && <button type="button" className="lr-cancel" disabled={busy} onClick={() => changeEntry(null)}>
              {editing ? 'Cancel' : 'Discard'}
            </button>}
            <button type="submit" className="ar-action" disabled={busy || (last && reports === null)}>
              {last ? <><LuSave/>{busy ? 'Saving…' : editing ? 'Save changes' : 'Save on this device'}</> :
                <>Next <span>· {steps[step + 1]}</span><LuArrowRight/></>}
            </button>
          </footer>
          <small className="lr-local"><LuHardDrive/>Nothing is uploaded. {last ? 'A backup keeps a copy if you clear site data.' : 'Save on the final step to keep this report.'}</small>
          {reports === null && <p role="alert">Can’t read local reports. Download a draft before leaving.</p>}
          {(error || reports === null) && draft.account.trim() &&
            <Downloads reports={[prepareReport(draft, editing)]} files={files} label="Download draft"/>}
        </form>}
    </section>
  </div>
}
