import { api } from '../api/client'
import { quantityRank } from '../format'
import { usePolled } from '../hooks/usePolled'
import { QuantityChart } from './QuantityChart'
import { PERIODS, type PeriodId } from '../periods'

const REFRESH_MS = 60_000

export function ReadingsPanel({ roomId, periodId }: { roomId: string; periodId: PeriodId }) {
  const period = PERIODS.find((p) => p.id === periodId) ?? PERIODS[0]

  const { data, error, loading } = usePolled(
    `${roomId}/${period.id}`,
    async (signal) => {
      const to = new Date()
      const from = new Date(to.getTime() - period.hours * 3600 * 1000)
      const [series, gaps] = await Promise.all([
        api.readings(roomId, from, to, period.bucketMinutes, signal),
        api.gaps(roomId, from, to, signal),
      ])
      return { from, to, series, gaps }
    },
    REFRESH_MS,
  )

  if (loading) return <p className="placeholder">Loading readings…</p>
  if (!data) return <div className="banner">{error}</div>

  const series = [...data.series].sort(
    (a, b) => quantityRank(a.quantity) - quantityRank(b.quantity),
  )
  return (
    <>
      {error && <div className="banner">{error} The plots below may be out of date.</div>}
      {series.length === 0 ? (
        <p className="placeholder">No readings for this room in the selected period.</p>
      ) : (
        <div className="chart-grid">
          {series.map((s) => (
            <QuantityChart
              key={s.quantity}
              series={s}
              gaps={data.gaps.filter((g) => g.quantity === s.quantity)}
              from={data.from}
              to={data.to}
              bucketMinutes={period.bucketMinutes}
            />
          ))}
        </div>
      )}
    </>
  )
}
