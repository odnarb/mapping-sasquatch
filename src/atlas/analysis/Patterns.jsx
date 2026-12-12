import { useMemo, useRef } from 'react'
import { LuChartNoAxesColumn, LuDownload, LuInfo, LuX } from 'react-icons/lu'
import { countLabel, reportCount } from '../model'
import { compareRegions, distribution, missing, reportsCSV } from './metrics'
import { mentionFields } from './terms'
import './patterns.css'

const titles = {
  Month: 'Encounter month',
  Season: 'Reported season',
  Decade: 'Encounter decade',
  Time: 'Time mentions',
  Environment: 'Terrain mentions',
}

const methods = {
  Month: 'Only reviewed dates with a single month appear in the bars. Year-only dates, multiple dates and unresolved dates stay available under “No month”.',
  Season: 'The season comes from the original BFRO season field. No season is inferred from a date, so a report can have a season even when its month is unclear.',
  Decade: 'Each bar uses the reviewed encounter year. All years before 1940 share the first bar. The most recent decade is incomplete. Multiple dates and unresolved years stay available under “No single year”.',
  Time: 'Each bar counts reports that mention these words in the BFRO time and conditions field. Clock times are not converted to time periods.',
  Environment: 'Each bar counts reports that mention these words in the BFRO environment field. Singular and plural forms are included.',
}

function shortLabel(axis, name) {
  if (axis === 'Month') return name.slice(0, 3)
  if (axis === 'Decade') return name === 'Before 1940' ? '<40' : '’' + name.slice(2, 4)
  if (name === 'Afternoon') return 'Aft.'
  if (name === 'Evening') return 'Eve.'
  return name
}

function saveCSV(matches) {
  const link = document.createElement('a')
  const file = new Blob(['\ufeff', reportsCSV(matches)], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(file)
  link.href = url
  link.download = 'bfro-reports.csv'
  document.body.append(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(url), 30000)
}

function StudyDialog({ title, dialog, children }) {
  return <dialog className="pa-dialog" ref={dialog} aria-label={title}
    onClick={event => { if (event.target === dialog.current) dialog.current.close() }}>
    <div>
      <div className="pa-dialog-head">
        <h2>{title}</h2>
        <button type="button" aria-label="Close dialog" onClick={() => dialog.current.close()}><LuX/></button>
      </div>
      {children}
    </div>
  </dialog>
}

function RegionTable({ regions, total, selected, bucket }) {
  return <>
    <p>{bucket
      ? `${bucket} · ${countLabel(selected)} of ${reportCount(total)}. Each line shows the selected share of that region’s filtered reports.`
      : `${reportCount(total)} across ${regions.length} ${regions.length === 1 ? 'region' : 'regions'}. Each line shows that region’s share of the filtered reports.`}
      {' '}Totals include list-only reports.</p>
    <table>
      <thead><tr><th>Region</th><th>Total</th><th>{bucket ? 'Selected' : 'Share'}</th><th>Mapped</th></tr></thead>
      <tbody>{regions.map(({ region, count, total: base, mapped }) => (
        <tr key={region}>
          <th scope="row">{region}<span className="pa-ratio" aria-hidden="true"><i style={{ width: count / (bucket ? base : total) * 100 + '%' }}/></span></th>
          <td>{countLabel(base)}</td>
          <td>{bucket ? countLabel(count) : count / total < .001 ? '<0.1%' : (100 * count / total).toFixed(1) + '%'}</td>
          <td>{countLabel(mapped)}</td>
        </tr>
      ))}</tbody>
    </table>
    <p>Mapped counts include only selected reports with coordinates. Reporting activity varies by place and time.</p>
  </>
}

export default function Patterns({ reports, matches, axis, bucket, onChange, showOthers, onShowOthers }) {
  const help = useRef(null)
  const comparison = useRef(null)
  const { bars, max, unknown } = useMemo(() => distribution(reports, axis), [reports, axis])
  const regions = useMemo(() => compareRegions(reports, matches), [reports, matches])
  const terms = mentionFields[axis]?.terms
  const select = value => onChange(axis, bucket === value ? '' : value)
  return <section className="pa-chart" aria-label="Analyze reports">
    <div className="pa-axes" role="group" aria-label="Group by">
      {Object.keys(titles).map(choice => <button key={choice} type="button" aria-pressed={axis === choice}
        onClick={() => { if (axis !== choice) onChange(choice, '') }}>
        {choice === 'Environment' ? 'Terrain' : choice}
      </button>)}
    </div>
    <div className="pa-heading">
      <button type="button" onClick={() => help.current.showModal()} aria-label={`How we count ${titles[axis].toLowerCase()}`}>
        {titles[axis]} <LuInfo/>
      </button>
      {bucket ? <label>
        <input type="checkbox" checked={showOthers} onChange={event => onShowOthers(event.target.checked)}/>
        Show others
      </label> : <span>{reportCount(reports.length)}</span>}
    </div>
    <div role="group" aria-label={titles[axis]} className="pa-bars" data-axis={axis}>
      {bars.map(({ label, count }) => {
        const description = `${label} · ${reportCount(count)}`
        return <button type="button" key={label} title={description} aria-label={description}
          aria-pressed={label === bucket} onClick={() => select(label)} disabled={!count && label !== bucket}>
          <span className="pa-bar" style={{ height: 100 * count / max + '%' }}>
            <b>{countLabel(count)}</b>
          </span>
          <span className="pa-tick">{shortLabel(axis, label)}</span>
        </button>
      })}
    </div>
    {terms && <p className="pa-note">A report can mention several terms. Untagged reports may lack details or use other words.</p>}
    <div className="pa-actions">
      <button type="button" className="pa-missing" aria-pressed={bucket === missing[axis]}
        onClick={() => select(missing[axis])} disabled={!unknown && bucket !== missing[axis]}>
        {missing[axis]} · {countLabel(unknown)}
      </button>
      <button type="button" title="Compare regions" aria-label="Compare regions" disabled={!regions.length}
        onClick={() => comparison.current.showModal()}><LuChartNoAxesColumn/> Compare</button>
      <button type="button" title={`Download ${reportCount(matches.length)} as CSV`} disabled={!matches.length}
        aria-label={`Download ${reportCount(matches.length)} as CSV`} onClick={() => saveCSV(matches)}><LuDownload/> CSV</button>
    </div>
    <StudyDialog dialog={comparison} title="Compare regions">
      <RegionTable regions={regions} total={reports.length} selected={matches.length} bucket={bucket}/>
    </StudyDialog>
    <StudyDialog dialog={help} title={titles[axis]}>
      <p>{methods[axis]}</p>
      {terms && <>
        <dl>{Object.entries(terms).map(([tag, words]) => <div key={tag}><dt>{tag}</dt><dd>{words.join(', ')}</dd></div>)}</dl>
        <p>Each report counts once per matching group. A mention can describe the surrounding context. A missing field and an unmatched description both count under “{missing[axis]}”.</p>
      </>}
      <p>These counts include reports without map points. Several reports may refer to one event. Differences in reporting activity can affect the pattern.</p>
      <p>Select a bar to filter the map and list. Select it again to clear. The CSV includes all selected reports, their location status and any matching terms.</p>
    </StudyDialog>
  </section>
}
