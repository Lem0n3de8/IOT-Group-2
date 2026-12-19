import type { LatestReading, Quantity } from '../api/client'
import type { RoomWithReadings } from '../hooks/useRoomReadings'

// Display order and labels. `Record` makes TypeScript complain if the contract adds a quantity.
const QUANTITIES: Record<Quantity, { label: string; order: number; decimals: number }> = {
  temperature: { label: 'Temperature', order: 1, decimals: 1 },
  humidity: { label: 'Humidity', order: 2, decimals: 0 },
  co2: { label: 'CO₂', order: 3, decimals: 0 },
  airQuality: { label: 'Air quality', order: 4, decimals: 0 },
  sound: { label: 'Noise', order: 5, decimals: 0 },
  light: { label: 'Light', order: 6, decimals: 0 },
  pressure: { label: 'Pressure', order: 7, decimals: 0 },
}

export function RoomCard({ room, readings, error }: RoomWithReadings) {
  const sorted = [...readings].sort(
    (a, b) => QUANTITIES[a.quantity].order - QUANTITIES[b.quantity].order,
  )
  const staleCount = readings.filter((r) => r.stale).length

  return (
    <article className="card" aria-labelledby={`room-${room.id}`}>
      <header className="card-header">
        <h2 id={`room-${room.id}`}>{room.name}</h2>
        <div className="tags">
          <span className="tag">{room.capacity} seats</span>
          {room.accessible && <span className="tag">Accessible</span>}
        </div>
      </header>

      {error && <p className="card-message error">Readings unavailable: {error}</p>}
      {!error && readings.length === 0 && (
        <p className="card-message">No sensor data for this room yet.</p>
      )}
      {staleCount > 0 && (
        <p className="card-message warning">
          {staleCount === 1 ? '1 sensor has' : `${staleCount} sensors have`} stopped reporting; the
          last known value is shown.
        </p>
      )}

      {sorted.length > 0 && (
        <dl className="readings">
          {sorted.map((reading) => (
            <ReadingRow key={reading.quantity} reading={reading} />
          ))}
        </dl>
      )}
    </article>
  )
}

function ReadingRow({ reading }: { reading: LatestReading }) {
  const { label, decimals } = QUANTITIES[reading.quantity]
  return (
    <div className={reading.stale ? 'reading stale' : 'reading'}>
      <dt>
        {label}
        {reading.stale && <span className="stale-badge">stale</span>}
      </dt>
      <dd title={`Measured ${new Date(reading.timestamp).toLocaleString()}`}>
        <span className="value">{reading.value.toFixed(decimals)}</span>{' '}
        <span className="unit">{reading.unit}</span>
      </dd>
    </div>
  )
}
