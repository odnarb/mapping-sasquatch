import { useMemo, useSyncExternalStore } from 'react'
import { parseReports, storageKey } from './reports'

function subscribe(refresh) {
  function onStorage(event) {
    if (event.key === storageKey || event.key === null) refresh()
  }
  window.addEventListener('storage', onStorage)
  window.addEventListener(storageKey, refresh)
  return () => {
    window.removeEventListener('storage', onStorage)
    window.removeEventListener(storageKey, refresh)
  }
}

function read() {
  try { return localStorage.getItem(storageKey) ?? '[]' }
  catch { return null }
}

export function useLocalReports() {
  const raw = useSyncExternalStore(subscribe, read)
  return useMemo(() => {
    try { return parseReports(raw) }
    catch { return null }
  }, [raw])
}

export function useLocalReportCount() {
  return useLocalReports()?.length ?? null
}

// The browser's own storage event only reaches other tabs.
export function refreshLocalReports() {
  window.dispatchEvent(new Event(storageKey))
}
