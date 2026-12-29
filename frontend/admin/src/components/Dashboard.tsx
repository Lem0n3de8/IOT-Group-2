import { useState } from 'react'
import { api } from '../api/client'
import { useSession } from '../auth/context'
import { formatTime } from '../format'
import { usePolled } from '../hooks/usePolled'
import { PERIODS, type PeriodId } from '../periods'
import { ReadingsPanel } from './ReadingsPanel'
import { RoomInputsPanel } from './RoomInputsPanel'
import { SensorStatusPanel } from './SensorStatusPanel'

// The simulator pushes a sensor round every minute and a sensor turns stale after two missed rounds.
const STATUS_REFRESH_MS = 15_000

export function Dashboard() {
  const { session, logout } = useSession()
  const [chosenRoom, setChosenRoom] = useState<string>()
  const [periodId, setPeriodId] = useState<PeriodId>('6h')

  const overview = usePolled(
    'overview',
    async (signal) => {
      const [rooms, statuses] = await Promise.all([api.rooms(signal), api.sensorStatus(signal)])
      return { rooms, statuses }
    },
    STATUS_REFRESH_MS,
  )

  const rooms = overview.data?.rooms ?? []
  const roomId = chosenRoom ?? rooms[0]?.id
  const room = rooms.find((r) => r.id === roomId)
  const staleQuantities = (overview.data?.statuses ?? [])
    .filter((s) => s.roomId === roomId && s.stale)
    .map((s) => s.quantity)

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <h1>RoomRank admin</h1>
          <p className="subtitle">
            Sensors, readings and the input data behind the ranking
            {overview.updatedAt && <> · updated {formatTime(overview.updatedAt)}</>}
          </p>
        </div>
        <div className="status">
          {session?.demo && (
            <span
              className="pill warning"
              title="The Pi runs without an admin account (simulator mode)"
            >
              Demo session
            </span>
          )}
          <span className="muted">{session?.username}</span>
          <button type="button" onClick={() => logout()}>
            Log out
          </button>
        </div>
      </header>

      {overview.error && (
        <div className="banner" role="alert">
          {overview.error}
          {overview.data && ' The values below may be out of date.'}
        </div>
      )}
      {overview.loading && <p className="placeholder">Loading…</p>}

      {overview.data && (
        <SensorStatusPanel
          rooms={rooms}
          statuses={overview.data.statuses}
          updatedAt={overview.updatedAt}
          selectedRoom={roomId}
          onSelectRoom={setChosenRoom}
        />
      )}

      {room && (
        <>
          <div className="toolbar">
            <h2>
              {room.name}
              <span className="muted">
                {' '}
                · {room.capacity} seats{room.accessible ? ' · accessible' : ''}
              </span>
            </h2>
            <div className="controls">
              <label>
                Room{' '}
                <select value={room.id} onChange={(e) => setChosenRoom(e.target.value)}>
                  {rooms.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.name}
                    </option>
                  ))}
                </select>
              </label>
              <div className="segmented" role="group" aria-label="Period">
                {PERIODS.map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    aria-pressed={p.id === periodId}
                    onClick={() => setPeriodId(p.id)}
                  >
                    {p.label}
                  </button>
                ))}
              </div>
            </div>
          </div>

          <ReadingsPanel roomId={room.id} periodId={periodId} staleQuantities={staleQuantities} />
          <RoomInputsPanel roomId={room.id} />
        </>
      )}
    </div>
  )
}
