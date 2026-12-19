import { api } from '../api/client'
import { formatDateTime, formatEnd, startOfDay } from '../format'
import { usePolled } from '../hooks/usePolled'

const DAYS_AHEAD = 7

// The input data the ranking uses for this room: its facilities and its bookings (US12).
export function RoomInputsPanel({ roomId }: { roomId: string }) {
  const { data, error, loading } = usePolled(
    roomId,
    async (signal) => {
      // Days are Luxembourg days, whatever the browser's time zone (NFR14).
      const from = startOfDay(new Date())
      const to = startOfDay(new Date(from.getTime() + (DAYS_AHEAD + 1.5) * 24 * 3600 * 1000))
      const [facilities, events] = await Promise.all([
        api.facilities(roomId, signal),
        api.events(roomId, from, to, signal),
      ])
      return { facilities, events }
    },
    5 * 60_000,
  )

  return (
    <div className="inputs-grid">
      <section className="card">
        <div className="card-header">
          <h2>Facilities</h2>
        </div>
        {loading && <p className="placeholder">Loading…</p>}
        {!loading && !data && <p className="card-message error">{error}</p>}
        {data &&
          (data.facilities.length === 0 ? (
            <p className="placeholder">No facilities recorded.</p>
          ) : (
            <ul className="plain-list">
              {data.facilities.map((f) => (
                <li key={f.type}>
                  <span>{f.type}</span>
                  <strong>{f.quantity}</strong>
                </li>
              ))}
            </ul>
          ))}
      </section>

      <section className="card">
        <div className="card-header">
          <h2>Bookings</h2>
          <span className="muted">today and the next {DAYS_AHEAD} days</span>
        </div>
        {loading && <p className="placeholder">Loading…</p>}
        {!loading && !data && <p className="card-message error">{error}</p>}
        {data &&
          (data.events.length === 0 ? (
            <p className="placeholder">No bookings: the room is free the whole time.</p>
          ) : (
            <ul className="plain-list">
              {data.events.map((e) => (
                <li key={`${e.start}-${e.end}`}>
                  <span>{formatDateTime(e.start)}</span>
                  <span className="muted">until {formatEnd(e.start, e.end)}</span>
                </li>
              ))}
            </ul>
          ))}
      </section>
    </div>
  )
}
