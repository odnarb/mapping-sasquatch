import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { between, home } from './projection.mjs'
import { createGoogle } from './google.mjs'

const outline = new URLSearchParams(window.location.search).get('map') === 'outline'
export const mapsKey = outline ? '' : import.meta.env.VITE_GOOGLE_MAPS_API_KEY

function measure(host, patterns, collapsed) {
  const width = host.clientWidth, height = host.clientHeight
  const mobile = window.innerWidth <= 760
  return {
    width, height, top: patterns ? 60 : mobile ? 117 : 80,
    bottom: patterns || height < 340 ? 42 : collapsed ? 85 : mobile ? 122 : 144,
  }
}

// Keep Google’s camera uncontrolled during normal drag/pinch gestures. Only an
// explicit navigation command starts a flight. Switching modes retains the map.
export function useCamera(host, patterns, collapsed, onInterrupt) {
  const [view, setView] = useState(null)
  const [camera, setCamera] = useState(null)
  const [source, setSource] = useState(mapsKey ? 'loading' : 'outline')
  const [driver, setDriver] = useState(null)
  const current = useRef(null)
  const flight = useRef(0)
  const stop = useCallback(() => {
    cancelAnimationFrame(flight.current)
    flight.current = 0
  }, [])
  const interrupt = useCallback(() => {
    stop()
    onInterrupt()
  }, [onInterrupt, stop])
  const changed = useCallback(next => {
    const previous = current.current
    if (previous && previous.lat === next.lat && previous.lng === next.lng && previous.zoom === next.zoom) return
    current.current = next
    setCamera(next)
  }, [])
  const googleReady = useCallback(() => setSource(s => s === 'loading' ? 'google' : s), [])
  const fallback = useCallback(() => setSource('outline'), [])

  useLayoutEffect(() => {
    const element = host.current
    const resize = () => {
      const next = measure(element, patterns, collapsed)
      if (!next.width || !next.height) return
      setView(next)
      if (!current.current) changed(home(next))
    }
    const observer = new ResizeObserver(resize)
    observer.observe(element)
    resize()
    return () => observer.disconnect()
  }, [host, patterns, collapsed, changed])

  useEffect(() => {
    if (source !== 'loading' && source !== 'google') return
    const previous = window.gm_authFailure
    window.gm_authFailure = fallback
    const timer = source === 'loading' && window.setTimeout(fallback, 12500)
    return () => {
      if (timer) clearTimeout(timer)
      if (window.gm_authFailure === fallback) window.gm_authFailure = previous
    }
  }, [source, fallback])

  const ready = Boolean(view)
  useEffect(() => {
    if (!ready || (source !== 'google' && source !== 'outline')) return
    const element = host.current
    let mounted, stale = false
    const sync = next => { if (!stale) changed(next) }
    async function mount() {
      if (source === 'google') {
        mounted = createGoogle(element, current.current, sync, interrupt)
      } else {
        const { createOutline } = await import('./outline.mjs')
        if (stale) return
        mounted = await createOutline(element, current.current, sync, interrupt)
      }
      if (stale) mounted.destroy()
      else setDriver(mounted)
    }
    mount().catch(() => {
      if (!stale) setSource(source === 'google' ? 'outline' : 'error')
    })
    return () => {
      stale = true
      stop()
      mounted?.destroy()
      setDriver(null)
    }
  }, [ready, source, host, changed, interrupt, stop])

  const fly = useCallback((target, after) => {
    stop()
    const start = current.current
    if (!driver || !start) return
    const time = performance.now()
    const duration = matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 :
      Math.min(820, 320 + Math.abs(target.zoom - start.zoom) * 80)
    function step(timestamp) {
      const t = duration ? Math.max(0, Math.min(1, (timestamp - time) / duration)) : 1
      driver.move(t >= 1 ? target : between(start, target, t * t * (3 - 2 * t)))
      if (t < 1) flight.current = requestAnimationFrame(step)
      else {
        flight.current = 0
        after?.()
      }
    }
    flight.current = requestAnimationFrame(step)
  }, [driver, stop])

  return { view, camera, driver, fly, interrupt, source, googleReady, fallback }
}
