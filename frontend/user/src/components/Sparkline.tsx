import type { ReadingSeries } from '../api/client'

// A small trend line of the last hours, with the latest value marked. No axes: the exact values are in the text
// next to it, the line only shows whether it is rising, falling or steady.
export function Sparkline({ series, label }: { series?: ReadingSeries; label: string }) {
  const points = series?.readings ?? []
  if (points.length < 2) {
    return <span className="spark-empty">Collecting data…</span>
  }
  const W = 120
  const H = 28
  const values = points.map((p) => p.value)
  const min = Math.min(...values)
  const max = Math.max(...values)
  const span = max - min || 1
  const t0 = new Date(points[0].timestamp).getTime()
  const t1 = new Date(points[points.length - 1].timestamp).getTime()
  const x = (ts: string) => ((new Date(ts).getTime() - t0) / (t1 - t0 || 1)) * (W - 4) + 2
  const y = (v: number) => H - 3 - ((v - min) / span) * (H - 6)
  const last = points[points.length - 1]
  const trend = values[values.length - 1] - values[0]
  const direction = Math.abs(trend) < span * 0.15 ? 'steady' : trend > 0 ? 'rising' : 'falling'
  return (
    <svg
      className="spark"
      viewBox={`0 0 ${W} ${H}`}
      role="img"
      aria-label={`${label}: ${direction} over the last hours`}
    >
      <polyline points={points.map((p) => `${x(p.timestamp)},${y(p.value)}`).join(' ')} />
      <circle cx={x(last.timestamp)} cy={y(last.value)} r={2.5} />
    </svg>
  )
}
