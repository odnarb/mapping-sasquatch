import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { getGeography } from './geography.mjs'
import { X, Y, clamp } from './projection.mjs'

function canvasFor(canvas, projection, ratio = Math.min(window.devicePixelRatio || 1, 2)) {
  const { width, height } = projection
  if (canvas.width !== Math.round(width * ratio)) canvas.width = Math.round(width * ratio)
  if (canvas.height !== Math.round(height * ratio)) canvas.height = Math.round(height * ratio)
  const ctx = canvas.getContext('2d', { willReadFrequently: ratio < 1 })
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0)
  ctx.clearRect(0, 0, width, height)
  return ctx
}

function visiblePoints(reports, projection) {
  const result = []
  for (const row of reports) {
    if (!row.position) continue
    const [x, y] = projection.point(row.position)
    if (x >= -48 && y >= -48 && x < projection.width + 48 && y < projection.height + 48) {
      result.push({ x, y, id: row.id })
    }
  }
  return result
}

function dots(ctx, visible, radius, fill) {
  ctx.beginPath()
  for (const { x, y } of visible) {
    ctx.moveTo(x + radius, y)
    ctx.arc(x, y, radius, 0, Math.PI * 2)
  }
  ctx.fillStyle = fill
  ctx.fill()
}

// A single canvas avoids thousands of independently mounted DOM markers.
// The accompanying report list provides keyboard access to all matching rows.
export function Patterns({ reports, context, selected, projection, interact }) {
  const ref = useRef(null)
  useLayoutEffect(() => {
    const ctx = canvasFor(ref.current, projection)
    const matches = visiblePoints(reports, projection)
    const radius = clamp(Math.sqrt(projection.scale) / 37, 1.2, 5.4)
    const compact = radius < 2.6
    dots(ctx, visiblePoints(context, projection), Math.max(0.8, radius * 0.5), '#a6c1be69')
    dots(ctx, matches, radius * 1.9, compact ? '#c4ff6d14' : '#c4ff6d27')
    dots(ctx, matches, radius, compact ? '#d4fa77df' : '#d4fa77')
    if (!compact) {
      ctx.strokeStyle = '#f5ffdecc'
      ctx.lineWidth = 0.75
      ctx.stroke()
    }
    if (selected) {
      const active = matches.find(point => point.id === selected.id)
      if (active) {
        dots(ctx, [active], 8, '#f27932')
        ctx.lineWidth = 2
        ctx.stroke()
      }
    }
    interact.current = (x, y) => {
      let distance = 14, nearest
      for (const point of matches) {
        const d = Math.hypot(point.x - x, point.y - y)
        if (d < distance) { nearest = point.id; distance = d }
      }
      return nearest
    }
    return () => { interact.current = null }
  }, [reports, context, selected, projection, interact])
  return <canvas ref={ref} className="am-overlay am-hit" aria-hidden="true" />
}

// Draw relative concentration at the current scale. The kernel is deliberately
// in screen pixels, so this layer must not be read as reports per square mile.
export function Density({ reports, projection }) {
  const ref = useRef(null)
  const kernel = useMemo(() => {
    const stamp = document.createElement('canvas')
    stamp.width = stamp.height = 36
    const ctx = stamp.getContext('2d')
    const gradient = ctx.createRadialGradient(18, 18, 0, 18, 18, 18)
    gradient.addColorStop(0, 'rgba(0,0,0,.44)')
    gradient.addColorStop(1, 'transparent')
    ctx.fillStyle = gradient
    ctx.fillRect(0, 0, 36, 36)
    return stamp
  }, [])
  useLayoutEffect(() => {
    const canvas = ref.current
    // Rendering at half size keeps colorization cheap on high-density displays.
    const ctx = canvasFor(canvas, projection, 0.5)
    if (!canvas.width || !canvas.height) return
    for (const { x, y } of visiblePoints(reports, projection)) {
      ctx.drawImage(kernel, x - 36, y - 36, 72, 72)
    }
    const image = ctx.getImageData(0, 0, canvas.width, canvas.height)
    const d = image.data
    for (let i = 0; i < d.length; i += 4) {
      const t = d[i + 3] / 255
      d[i] = Math.min(255, t * 490)
      d[i + 1] = 166 - 119 * t
      d[i + 2] = Math.max(20, 161 - 211 * t)
      d[i + 3] = Math.min(222, t * 395)
    }
    ctx.putImageData(image, 0, 0)
  }, [projection, reports, kernel])
  return <canvas ref={ref} className="am-overlay am-density" aria-hidden="true" />
}

function stateShapes({ regions }) {
  return regions.filter(r => r.code).map(({ code, rings }) => {
    const path = new Path2D()
    for (const ring of rings) {
      ring.forEach(([lng, lat], i) => {
        if (i) path.lineTo(X(lng), Y(lat))
        else path.moveTo(X(lng), Y(lat))
      })
      path.closePath()
    }
    return { code, path }
  })
}

export function StateLayer({ region, interact, projection, camera, onError }) {
  const ref = useRef(null)
  const [shapes, setShapes] = useState(null)
  useEffect(() => {
    let canceled = false
    getGeography().then(data => {
      if (!canceled) setShapes(stateShapes(data))
    }).catch(() => { if (!canceled) onError() })
    return () => { canceled = true }
  }, [onError])
  useLayoutEffect(() => {
    if (!shapes) return
    const { width, height, scale } = projection
    const ctx = canvasFor(ref.current, projection)
    const tx = width / 2 - X(camera.lng) * scale
    const ty = height / 2 - Y(camera.lat) * scale
    ctx.save()
    ctx.translate(tx, ty)
    ctx.scale(scale, scale)
    for (const { code, path } of shapes) {
      const chosen = code === region
      ctx.fillStyle = chosen ? '#e05a212f' : '#134c4321'
      ctx.strokeStyle = chosen ? '#af4216' : '#214339ba'
      ctx.lineWidth = (chosen ? 2.5 : 1.15) / scale
      ctx.fill(path, 'evenodd')
      ctx.stroke(path)
    }
    ctx.restore()
    interact.current = (x, y) => {
      ctx.resetTransform()
      return shapes.find(({ path }) =>
        ctx.isPointInPath(path, (x - tx) / scale, (y - ty) / scale, 'evenodd'))?.code
    }
    return () => { interact.current = null }
  }, [shapes, projection, camera, interact, region])
  return <canvas ref={ref} className="am-overlay am-states" aria-hidden="true" />
}
