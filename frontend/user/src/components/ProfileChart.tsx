import type { Profile } from '../api/client'

// Small picture of a desired profile (the trapezoid of the brief's Figure 2): 1 = fully suitable, 0 = not at all.
export function ProfileChart({ profile, unit }: { profile: Profile; unit: string }) {
  const set = [profile.a, profile.b, profile.c, profile.d].filter(
    (x): x is number => x !== null && x !== undefined,
  )
  if (set.length === 0) return null
  const lo = Math.min(...set)
  const hi = Math.max(...set)
  const margin = (hi - lo || Math.abs(hi) || 1) * 0.25
  const min = lo - margin
  const max = hi + margin
  const W = 240
  const H = 66
  const x = (v: number) => ((v - min) / (max - min)) * W
  const top = 8
  const bottom = H - 24

  // Open sides (null) stay at 1 up to the edge of the picture.
  const a = profile.a ?? profile.b ?? null
  const b = profile.b ?? null
  const c = profile.c ?? null
  const d = profile.d ?? profile.c ?? null
  const points: [number, number][] = []
  if (b === null) points.push([0, top])
  else points.push([0, bottom], [x(a ?? b), bottom], [x(b), top])
  if (c === null) points.push([W, top])
  else points.push([x(c), top], [x(d ?? c), bottom], [W, bottom])

  // Labels closer than this (in chart units) would overlap: the second one goes on a lower line.
  const MIN_GAP = 30
  const ticks: { value: number; row: number }[] = []
  ;[...new Set(set)]
    .sort((p, q) => p - q)
    .forEach((value) => {
      const prev = ticks[ticks.length - 1]
      const tooClose = prev && prev.row === 0 && x(value) - x(prev.value) < MIN_GAP
      ticks.push({ value, row: tooClose ? 1 : 0 })
    })
  return (
    <svg
      className="profile-chart"
      viewBox={`0 0 ${W} ${H}`}
      role="img"
      aria-label={`Desired profile: fully suitable ${b ?? 'any'} to ${c ?? 'any'} ${unit}`}
    >
      <line x1={0} x2={W} y1={bottom} y2={bottom} className="axis" />
      <polyline points={points.map((p) => p.join(',')).join(' ')} className="shape" />
      {ticks.map((t) => (
        <text key={t.value} x={x(t.value)} y={bottom + 11 + t.row * 10} textAnchor="middle">
          {t.value}
        </text>
      ))}
    </svg>
  )
}
