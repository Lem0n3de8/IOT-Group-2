import { useEffect, useRef } from 'react'
import type { Profile, Quantity, RoomScore } from '../api/client'
import { formatSlot, formatTime } from '../format'
import { useRoomDetail } from '../hooks/useRoomDetail'
import { displayRoomName, facilityLabel, QUANTITY_LABEL } from '../labels'
import { describe, formatReading, shortUnit, showsNumber } from '../readings'
import { Sparkline } from './Sparkline'

interface Props {
  score: RoomScore
  /** The profiles used for the ranking (the user's changes, else the defaults), to describe the readings. */
  profiles: Partial<Record<Quantity, Profile>>
  onClose: () => void
}

const ORDER: Quantity[] = [
  'temperature',
  'humidity',
  'co2',
  'airQuality',
  'sound',
  'light',
  'pressure',
]

/** Side panel (full screen on a phone) with everything about one room. Esc or the close button closes it. */
export function RoomDetail({ score, profiles, onClose }: Props) {
  const { room, freeSlot } = score
  const { detail, loading, error } = useRoomDetail(room.id)
  const closeRef = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null
    closeRef.current?.focus()
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    document.addEventListener('keydown', onKey)
    document.body.classList.add('no-scroll')
    return () => {
      document.removeEventListener('keydown', onKey)
      document.body.classList.remove('no-scroll')
      opener?.focus() // back to the button that opened the panel
    }
  }, [onClose])

  const latest = [...(detail?.latest ?? [])].sort(
    (a, b) => ORDER.indexOf(a.quantity) - ORDER.indexOf(b.quantity),
  )
  const measuredAt = latest.reduce<string | null>(
    (t, r) => (t === null || r.timestamp > t ? r.timestamp : t),
    null,
  )

  return (
    <div className="panel-backdrop" onClick={onClose}>
      <aside
        className="panel"
        role="dialog"
        aria-modal="true"
        aria-labelledby="panel-title"
        onClick={(e) => e.stopPropagation()}
      >
        <header className="panel-header">
          <div>
            <h2 id="panel-title">{displayRoomName(room.name)}</h2>
            <div className="tags">
              <span className="tag">{room.capacity} seats</span>
              {room.accessible && <span className="tag">Accessible</span>}
              <span className="tag">{Math.round(score.score * 100)}% match</span>
            </div>
          </div>
          <button
            ref={closeRef}
            type="button"
            className="icon-button"
            onClick={onClose}
            aria-label="Close"
          >
            ×
          </button>
        </header>

        {error && (
          <p className="card-message error">
            The details of this room are not available right now.
          </p>
        )}
        {loading && <p className="placeholder">Loading…</p>}

        <section className="panel-section">
          <h3>Availability</h3>
          {freeSlot.start && freeSlot.end ? (
            <p>
              First free slot for you: <strong>{formatSlot(freeSlot.start, freeSlot.end)}</strong>
            </p>
          ) : (
            <p className="muted">No free slot in your time window.</p>
          )}
          {detail && (
            <>
              <h4>Booked in the next 24 hours</h4>
              {detail.events.length === 0 ? (
                <p className="muted">No bookings.</p>
              ) : (
                <ul className="bookings">
                  {detail.events.map((e) => (
                    <li key={e.start}>{formatSlot(e.start, e.end)}</li>
                  ))}
                </ul>
              )}
            </>
          )}
        </section>

        {detail && (
          <section className="panel-section">
            <h3>Right now</h3>
            {measuredAt && <p className="muted small">Measured at {formatTime(measuredAt)}</p>}
            {latest.length === 0 && <p className="muted">No sensor data for this room yet.</p>}
            <ul className="panel-readings">
              {latest.map((r) => {
                const d = describe(r.quantity, r.value, profiles[r.quantity])
                const series = detail.history.find((s) => s.quantity === r.quantity)
                return (
                  <li key={r.quantity} className={r.stale ? 'stale' : undefined}>
                    <span className={`dot ${r.stale ? '' : (d?.level ?? '')}`} aria-hidden="true" />
                    <span className="pr-label">{QUANTITY_LABEL[r.quantity]}</span>
                    <span
                      className="pr-value"
                      title={`${formatReading(r.quantity, r.value)} ${r.unit}`}
                    >
                      {d && <strong>{d.word}</strong>}
                      {(showsNumber(r.quantity) || !d) && (
                        <span className="num-text">
                          {' '}
                          {formatReading(r.quantity, r.value)} {shortUnit(r.unit)}
                        </span>
                      )}
                      {r.stale && <span className="stale-badge">no recent data</span>}
                    </span>
                    <Sparkline series={series} label={QUANTITY_LABEL[r.quantity]} />
                  </li>
                )
              })}
            </ul>
            <p className="muted small">Lines show the last 6 hours.</p>
          </section>
        )}

        {detail && (
          <section className="panel-section">
            <h3>Facilities</h3>
            {detail.facilities.length === 0 ? (
              <p className="muted">No facilities listed.</p>
            ) : (
              <ul className="facility-list">
                {detail.facilities.map((f) => (
                  <li key={f.type} className="tag">
                    {facilityLabel(f.type)}
                    {f.quantity > 1 && ` × ${f.quantity}`}
                  </li>
                ))}
              </ul>
            )}
          </section>
        )}
      </aside>
    </div>
  )
}
