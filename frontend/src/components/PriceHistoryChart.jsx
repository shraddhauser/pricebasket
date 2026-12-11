// Price-trend mini chart for one product: one line per platform over the last N days.
// Plain SVG (no chart library). Hover/tap shows a crosshair + tooltip; a table view is always one click away.
import { useEffect, useMemo, useRef, useState } from 'react'
import api, { errorMessage } from '../api/client'
import { exactTime, rupee } from '../utils/format'

// Fixed colour per platform (follows the entity, never its rank). Validated as a 3-colour set for
// colour-blind separation; two of them are below 3:1 contrast, so the legend + table view are required.
const SERIES_COLORS = { blinkit: '#00b894', zepto: '#257de0', instamart: '#f47230' }
const FALLBACK_COLOR = '#666666'

const W = 560
const H = 170
const PAD = { top: 12, right: 12, bottom: 22, left: 44 }

export default function PriceHistoryChart({ productId, days = 7 }) {
  const [series, setSeries] = useState(null)
  const [error, setError] = useState('')
  const [showTable, setShowTable] = useState(false)

  useEffect(() => {
    let cancelled = false
    api
      .get(`/compare/products/${productId}/history?days=${days}`)
      .then((r) => !cancelled && setSeries(r.data))
      .catch((e) => !cancelled && setError(errorMessage(e, 'Could not load price history.')))
    return () => {
      cancelled = true
    }
  }, [productId, days])

  if (error) return <p className="text-sm text-red-600">{error}</p>
  if (!series) return <div className="h-40 animate-pulse rounded-lg bg-gray-100" aria-label="Loading price history" />
  const pointCount = series.reduce((n, s) => n + s.points.length, 0)
  if (pointCount < 2)
    return <p className="text-sm text-gray-500">Not enough price history yet. Check back after a refresh.</p>

  return (
    <figure className="m-0 max-w-2xl">
      <figcaption className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs text-gray-600">
        <span className="font-medium text-gray-800">Price over the last {days} days</span>
        <span className="flex flex-wrap items-center gap-3">
          {series.map((s) => (
            <span key={s.platform_slug} className="flex items-center gap-1.5">
              <span
                className="inline-block h-0.5 w-4 rounded"
                style={{ background: SERIES_COLORS[s.platform_slug] || FALLBACK_COLOR }}
                aria-hidden="true"
              />
              {s.platform}
            </span>
          ))}
          <button className="text-green-700 hover:underline" onClick={() => setShowTable(!showTable)}>
            {showTable ? 'Show chart' : 'Show table'}
          </button>
        </span>
      </figcaption>
      {showTable ? <HistoryTable series={series} /> : <LineChart series={series} />}
    </figure>
  )
}

function LineChart({ series }) {
  const svgRef = useRef(null)
  const [hoverTime, setHoverTime] = useState(null)

  const geo = useMemo(() => {
    const all = series.flatMap((s) => s.points.map((p) => ({ t: new Date(p.scraped_at).getTime(), price: p.price })))
    const tMin = Math.min(...all.map((p) => p.t))
    const tMax = Math.max(...all.map((p) => p.t))
    // Whole-rupee ticks, evenly spaced, with a little room above and below the data.
    const low = Math.min(...all.map((p) => p.price))
    const high = Math.max(...all.map((p) => p.price))
    const step = Math.max(1, Math.ceil((high - low + 2) / 3))
    const yMin = Math.max(0, Math.floor(low) - 1)
    const yMax = yMin + step * 3
    const x = (t) => PAD.left + ((t - tMin) / Math.max(1, tMax - tMin)) * (W - PAD.left - PAD.right)
    const y = (v) => PAD.top + (1 - (v - yMin) / (yMax - yMin)) * (H - PAD.top - PAD.bottom)
    const yTicks = [0, 1, 2, 3].map((i) => yMin + i * step)
    const dayMs = 86400000
    const xTicks = []
    for (let t = Math.ceil(tMin / dayMs) * dayMs; t <= tMax; t += dayMs) xTicks.push(t)
    const times = [...new Set(all.map((p) => p.t))].sort((a, b) => a - b)
    return { x, y, yTicks, xTicks, times, tMin, tMax }
  }, [series])

  // Latest point of a series at or before time t (prices are a step: they hold until the next scrape).
  const valueAt = (s, t) => {
    let found = null
    for (const p of s.points) {
      if (new Date(p.scraped_at).getTime() <= t) found = p
      else break
    }
    return found
  }

  const onMove = (event) => {
    const box = svgRef.current.getBoundingClientRect()
    const svgX = ((event.clientX - box.left) / box.width) * W
    let nearest = geo.times[0]
    for (const t of geo.times) if (Math.abs(geo.x(t) - svgX) < Math.abs(geo.x(nearest) - svgX)) nearest = t
    setHoverTime(nearest)
  }

  const hoverX = hoverTime !== null ? geo.x(hoverTime) : null
  const hoverRows = hoverTime !== null ? series.map((s) => ({ s, p: valueAt(s, hoverTime) })).filter((r) => r.p) : []

  return (
    <div className="relative">
      <svg
        ref={svgRef}
        viewBox={`0 0 ${W} ${H}`}
        className="h-auto w-full touch-none select-none"
        role="img"
        aria-label="Line chart of price per platform over time. Use the table view for exact values."
        onPointerMove={onMove}
        onPointerDown={onMove}
        onPointerLeave={() => setHoverTime(null)}
      >
        {geo.yTicks.map((v) => (
          <g key={v}>
            <line x1={PAD.left} x2={W - PAD.right} y1={geo.y(v)} y2={geo.y(v)} stroke="#e5e7eb" strokeWidth="1" />
            <text x={PAD.left - 6} y={geo.y(v) + 4} textAnchor="end" fontSize="11" fill="#6b7280">
              {rupee(v)}
            </text>
          </g>
        ))}
        {geo.xTicks.map((t) => (
          <text key={t} x={geo.x(t)} y={H - 6} textAnchor="middle" fontSize="11" fill="#6b7280">
            {new Date(t).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })}
          </text>
        ))}
        {series.map((s) => (
          <polyline
            key={s.platform_slug}
            fill="none"
            stroke={SERIES_COLORS[s.platform_slug] || FALLBACK_COLOR}
            strokeWidth="2"
            strokeLinejoin="round"
            strokeLinecap="round"
            points={s.points.map((p) => `${geo.x(new Date(p.scraped_at).getTime())},${geo.y(p.price)}`).join(' ')}
          />
        ))}
        {hoverX !== null && (
          <g pointerEvents="none">
            <line x1={hoverX} x2={hoverX} y1={PAD.top} y2={H - PAD.bottom} stroke="#9ca3af" strokeWidth="1" />
            {hoverRows.map(({ s, p }) => (
              <circle
                key={s.platform_slug}
                cx={hoverX}
                cy={geo.y(p.price)}
                r="4"
                fill={SERIES_COLORS[s.platform_slug] || FALLBACK_COLOR}
                stroke="#fff"
                strokeWidth="2"
              />
            ))}
          </g>
        )}
        {/* transparent hit area bigger than the lines */}
        <rect x={PAD.left} y={0} width={W - PAD.left - PAD.right} height={H} fill="transparent" />
      </svg>
      {hoverTime !== null && (
        <div
          className="pointer-events-none absolute top-0 z-10 min-w-40 rounded-lg border bg-white p-2 text-xs shadow-md"
          style={
            hoverX / W > 0.55 ? { right: `${100 - (hoverX / W) * 100 + 2}%` } : { left: `${(hoverX / W) * 100 + 2}%` }
          }
          role="status"
        >
          <p className="mb-1 font-medium text-gray-800">{exactTime(new Date(hoverTime).toISOString())}</p>
          {hoverRows.map(({ s, p }) => (
            <p key={s.platform_slug} className="flex items-center justify-between gap-3 text-gray-700">
              <span className="flex items-center gap-1.5">
                <span
                  className="inline-block h-2 w-2 rounded-full"
                  style={{ background: SERIES_COLORS[s.platform_slug] || FALLBACK_COLOR }}
                />
                {s.platform}
              </span>
              <span className="font-medium text-gray-900">
                {rupee(p.price)}
                {!p.in_stock && <span className="ml-1 font-normal text-red-600">out of stock</span>}
              </span>
            </p>
          ))}
        </div>
      )}
    </div>
  )
}

function HistoryTable({ series }) {
  const times = [...new Set(series.flatMap((s) => s.points.map((p) => p.scraped_at)))].sort().reverse()
  const lookup = Object.fromEntries(
    series.map((s) => [s.platform_slug, Object.fromEntries(s.points.map((p) => [p.scraped_at, p]))]),
  )
  return (
    <div className="max-h-56 overflow-auto rounded-lg border">
      <table className="w-full text-left text-xs">
        <thead className="sticky top-0 bg-gray-50">
          <tr>
            <th className="px-2 py-1.5 font-medium">Time</th>
            {series.map((s) => (
              <th key={s.platform_slug} className="px-2 py-1.5 text-right font-medium">
                {s.platform}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y">
          {times.map((t) => (
            <tr key={t}>
              <td className="px-2 py-1 text-gray-600">{exactTime(t)}</td>
              {series.map((s) => {
                const p = lookup[s.platform_slug][t]
                return (
                  <td key={s.platform_slug} className="px-2 py-1 text-right">
                    {p ? rupee(p.price) : '—'}
                    {p && !p.in_stock && <span className="ml-1 text-red-600">(out)</span>}
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
