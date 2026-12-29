import { useCallback, useEffect, useMemo, useState } from 'react'
import { readArchiveFile } from './model'

const base = import.meta.env.BASE_URL + 'bfro-reviewed/'
const key = 'mapping-sasquatch.saved.v1'
const indexOnly = import.meta.env.BFRO_INDEX_ONLY

function useFile(file, reportId) {
  const [result, setResult] = useState({})
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    if (!file) return
    const controller = new AbortController()
    async function read() {
      try {
        const response = await fetch(base + file, { signal: controller.signal })
        const data = await readArchiveFile(response, reportId)
        if (!controller.signal.aborted) setResult({ file, data })
      } catch {
        if (!controller.signal.aborted) setResult({ file, error: 'Couldn’t open the local BFRO ' + (reportId == null ? 'index.' : 'report.') })
      }
    }
    read()
    return () => controller.abort()
  }, [file, reportId, attempt])
  const retry = () => { setResult({}); setAttempt(n => n + 1) }
  return file && result.file === file ? { ...result, retry } : { loading: Boolean(file), retry }
}

export function useIndex(needed) {
  // Independent collections and local submissions work without a BFRO index.
  // Once opened, retain the map's filters, selection and camera across routes.
  const [opened, setOpened] = useState(needed)
  useEffect(() => { if (needed) setOpened(true) }, [needed])
  return useFile(opened || needed ? 'index.json' : null)
}

export function useReport(row) {
  const result = useFile(row && !indexOnly ? `reports/${row.id}.json` : null, row?.id)
  // Never show the previous report while switching pins before a fetch completes.
  const selected = useMemo(() => {
    if (!row) return row
    if (indexOnly || result.data === null) return { ...row, indexOnly: true }
    return result.data ? { ...result.data, ...row } : row
  }, [row, result.data])
  return { ...result, selected }
}

function loadSaved() {
  try {
    return new Set(JSON.parse(localStorage.getItem(key) || '[]').filter(Number.isInteger))
  } catch {
    return new Set()
  }
}

export function useBookmarks() {
  const [saved, setSaved] = useState(loadSaved)
  const [temporary, setTemporary] = useState(false)
  const toggleSave = useCallback(id => {
    setSaved(previous => {
      const next = new Set(previous)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }, [])
  useEffect(() => {
    try { localStorage.setItem(key, JSON.stringify([...saved])) }
    catch { setTemporary(true) }
  }, [saved])
  return { saved, toggleSave, temporary }
}
