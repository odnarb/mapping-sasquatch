import { useState } from 'react'
import { LuChevronDown, LuPencil, LuTrash2 } from 'react-icons/lu'
import { Attachments, Downloads } from './Files'
import { answersFor, fields, groups, steps } from './questions'

const sections = [
  ['perspective', 'reference'],
  ['location', 'when', 'duration', 'distance', 'activity', 'lighting', 'surroundings', 'conditions', 'witnesses'],
  [],
  ['witnessNotes', 'aftermath', 'alternatives'],
]

function Facts({ pairs }) {
  const values = pairs.filter(([, value]) => value?.length)
  if (!values.length) return null
  return <dl>{values.map(([name, value]) => <div key={name}>
    <dt>{name}</dt><dd>{Array.isArray(value) ? value.join(' · ') : value}</dd>
  </div>)}</dl>
}

export function Review({ row, files, go }) {
  return <div className="lr-review">
    {sections.map((keys, index) => {
      const present = index === 0 || keys.some(key => row[key]?.length) ||
        (index === 2 && row.observations.length) || (index === 3 && row.attachments?.length)
      if (!go && !present) return null
      return <section key={index}>
        <header><h3>{steps[index]}</h3>
          {go && <button type="button" className="ar-link" onClick={() => go(index)}
            aria-label={`Edit ${steps[index]}`}><LuPencil/>{present ? 'Edit' : 'Add'}</button>}
        </header>
        {index === 0 && <p>{row.account || 'Write your account before saving.'}</p>}
        <Facts pairs={keys.map(key => [fields[key], row[key]])}/>
        {index === 2 && row.observations.map(name => {
          const item = answersFor(row, name)
          return <div className="lr-answer" key={name}>
            <h4>{groups[name].title}</h4>
            <Facts pairs={[
              ['Descriptions', item.tags], ['When', item.timing], ['Perception', item.perception],
              ['Sensation', item.sensation], ['Timing relative to sound', item.sequence],
              ['Words or thoughts', item.message], ['Notes', item.notes],
            ]}/>
          </div>
        })}
        {index === 3 && !!row.attachments?.length && <Attachments row={row} files={files}/>}
      </section>
    })}
  </div>
}

function Entry({ report, edit, remove, busy, highlight }) {
  const [opened, setOpened] = useState(highlight)
  const [confirm, setConfirm] = useState(false)
  return <details className="lr-entry" open={opened} onToggle={event => {
    setOpened(event.currentTarget.open)
    setConfirm(false)
  }}>
    <summary>
      <span>
        <strong>{report.location || report.account.slice(0, 65)}</strong>
        <small>{report.when || 'Date unknown'}{!!report.attachments?.length && ' · ' + report.attachments.length + (report.attachments.length === 1 ? ' file' : ' files')}</small>
      </span>
      <LuChevronDown aria-hidden/>
    </summary>
    {opened && <>
      <div className="lr-row">
        <small>Saved {new Date(report.updatedAt).toLocaleString()}</small>
        {confirm ? <>
          <p>Delete this report and its files from this browser? This can’t be undone.</p>
          <button className="ar-outline" disabled={busy} onClick={() => setConfirm(false)}>Keep report</button>
          <button className="ar-link" disabled={busy} onClick={() => remove(report)}>Yes, delete</button>
        </> : <>
          <button className="ar-link" disabled={busy} onClick={() => edit(report)}><LuPencil/>Edit</button>
          <button className="ar-link" disabled={busy} onClick={() => setConfirm(true)}><LuTrash2/>Delete</button>
        </>}
      </div>
      <Review row={report}/>
      <Downloads reports={[report]}/>
    </>}
  </details>
}

export function Library({ reports, ...actions }) {
  if (!reports) return <p role="alert">Can’t read local storage. Check your browser’s site data settings.</p>
  if (!reports.length) return <p>After you save an encounter, you can come back here to read it, make changes or download a backup.</p>
  return <>
    <Downloads reports={reports} label="Download all"/>
    <small>JSON includes file descriptions. Choose ZIP to keep the original files too.</small>
    <div>{reports.map(report => <Entry key={report.id + report.updatedAt} report={report} {...actions}
      highlight={report.id === actions.highlight}/>)}</div>
  </>
}
