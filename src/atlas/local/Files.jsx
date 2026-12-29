import { useEffect, useRef, useState } from 'react'
import { LuCamera, LuDownload, LuFile, LuFileArchive, LuFilm, LuMic, LuPaperclip, LuX } from 'react-icons/lu'
import { fileSources, options } from './questions'
import { getMedia, makeAttachment, exportMediaZip } from './media'
import { exportReports } from './reports'

function size(bytes) {
  if (bytes < 1024) return bytes + ' bytes'
  if (bytes < 1024 ** 2) return (bytes / 1024).toFixed(1) + ' KB'
  return (bytes / 1024 ** 2).toFixed(1) + ' MB'
}

function download(blob, name) {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 30000)
}

function Preview({ attachment, file }) {
  const { name, id, type } = attachment
  const [url, setUrl] = useState('')
  const [unavailable, setUnavailable] = useState(false)
  const [unsupported, setUnsupported] = useState(false)
  const image = /^image\/(jpeg|png|gif|webp|bmp|avif|heic|heif)$/i.test(type)
  const audio = type.startsWith('audio/')
  const video = type.startsWith('video/')
  const previewType = image || audio || video ? type : 'application/octet-stream'
  useEffect(() => {
    let active = true, objectURL
    async function load() {
      try {
        const blob = file ?? await getMedia(id)
        if (!active) return
        if (!blob) return setUnavailable(true)
        objectURL = URL.createObjectURL(blob.slice(0, blob.size, previewType))
        setUrl(objectURL)
      } catch { if (active) setUnavailable(true) }
    }
    load()
    return () => {
      active = false
      if (objectURL) URL.revokeObjectURL(objectURL)
    }
  }, [file, id, previewType])
  const props = { src: url, onError: () => setUnsupported(true) }
  // Unknown formats stay download-only. Never embed a document as an active page.
  return <div className="lr-original">
    <span><LuFile aria-hidden/>{name} <small>{size(attachment.size)}</small></span>
    {unavailable ? <small role="alert">Original unavailable. Remove it and attach the original again.</small> :
      url && <>
        <a className="ar-link" href={url} download={name} aria-label={`Download ${name}`}><LuDownload/>Download</a>
        {unsupported ? <small>Preview unavailable for this format.</small> :
          image ? <img {...props} alt={attachment.caption || name}/> :
            audio ? <audio {...props} aria-label={name} controls preload="metadata"/> :
              video ? <video {...props} aria-label={name} controls playsInline preload="metadata"/> : null}
      </>}
  </div>
}

export function Attachments({ row, files, change }) {
  const [dragging, setDragging] = useState(false)
  const [warning, setWarning] = useState('')
  const picker = useRef(null)
  const attachments = row.attachments ?? []
  function add(list) {
    const updated = [...attachments]
    const pending = new Map(files)
    let skipped = 0
    for (const file of list) {
      if (!file.size || updated.some(a => a.name === file.name && a.size === file.size && a.lastModified === file.lastModified)) {
        skipped++
        continue
      }
      const item = makeAttachment(file)
      pending.set(item.id, file)
      updated.push(item)
    }
    setWarning(skipped ? `Skipped ${skipped} empty or duplicate file${skipped > 1 ? 's' : ''}.` : '')
    change(updated, pending)
  }
  function edit(id, patch) {
    change(attachments.map(item => item.id === id ? { ...item, ...patch } : item), files)
  }
  function remove(id) {
    const pending = new Map(files)
    pending.delete(id)
    setWarning('')
    change(attachments.filter(item => item.id !== id), pending)
  }
  return <div className="lr-files">
    {change && <>
      <input type="file" multiple ref={picker} hidden aria-label="Attach files"
        onChange={e => { add(e.target.files); e.target.value = '' }}/>
      <button type="button" className="lr-drop" onClick={() => picker.current.click()}
        onDragOver={e => { e.preventDefault(); setDragging(true) }}
        onDragLeave={() => setDragging(false)} data-over={dragging}
        onDrop={e => { e.preventDefault(); setDragging(false); add(e.dataTransfer.files) }}>
        <span><LuCamera/><LuFilm/><LuMic/></span>
        <strong><LuPaperclip/>Choose files <span>or drop them here</span></strong>
        <small>Photos, video, audio, sketches, documents and other files</small>
      </button>
      <small>Originals stay in this browser. Files can include GPS, voices or faces. Check them before sharing a backup.</small>
      {warning && <p role="status">{warning}</p>}
    </>}
    {attachments.map(a => <div key={a.id} className="lr-file">
      <Preview attachment={a} file={files?.get(a.id)}/>
      {change ? <>
        <label className="lr-field">File notes
          <input placeholder="What should someone look or listen for? Add a time code if useful."
            maxLength={1200} value={a.caption} onChange={e => edit(a.id, { caption: e.target.value })}/>
        </label>
        <div className="lr-grid">
          <label className="lr-field">Recorded by
            <select value={a.source ?? ''} onChange={e => edit(a.id, { source: e.target.value })}>
              <option value="">Choose if known</option>
              {fileSources.map(v => <option key={v}>{v}</option>)}
            </select>
          </label>
          <label className="lr-field">When captured
            <select value={a.timing ?? ''} onChange={e => edit(a.id, { timing: e.target.value })}>
              <option value="">Relative to the encounter</option>
              {options.timing.map(v => <option key={v}>{v}</option>)}
            </select>
          </label>
        </div>
        <button type="button" aria-label={`Remove ${a.name}`} className="ar-link" onClick={() => remove(a.id)}><LuX/>Remove file</button>
      </> : <>
        {a.caption && <p>{a.caption}</p>}
        <small>{[a.source, a.timing === 'Unsure' ? 'Timing unknown' : a.timing && a.timing + ' the encounter'].filter(Boolean).join(' · ')}</small>
      </>}
    </div>)}
  </div>
}

export function Downloads({ reports, files, label = 'Download report' }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  if (!reports?.length) return null
  const name = 'local-reports-' + new Date().toISOString().slice(0, 10)
  async function backup() {
    setBusy(true)
    setError('')
    try { download(await exportMediaZip(reports, files), name + '.zip') }
    catch (err) { setError(err.message || 'Couldn’t create a backup. Try downloading files individually.') }
    finally { setBusy(false) }
  }
  return <div className="lr-row">
    <button type="button" className="ar-link" onClick={() =>
      download(new Blob([exportReports(reports)], { type: 'application/json' }), name + '.json')}>
      <LuDownload/>{label} (JSON)
    </button>
    {reports.some(r => r.attachments?.length > 0) &&
      <button type="button" disabled={busy} className="ar-link" onClick={backup}>
        <LuFileArchive/>{busy ? 'Preparing backup…' : 'Include originals (ZIP)'}
      </button>}
    {error && <p role="alert">{error}</p>}
  </div>
}
