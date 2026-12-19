import type { Room, SensorStatus } from '../api/client'
import { formatAge, quantityLabel, quantityRank } from '../format'

interface Props {
  rooms: Room[]
  statuses: SensorStatus[]
  updatedAt?: Date
  selectedRoom?: string
  onSelectRoom: (roomId: string) => void
}

// One row per room, one column per measured quantity: which sensors report and which are stale (US14).
export function SensorStatusPanel({
  rooms,
  statuses,
  updatedAt,
  selectedRoom,
  onSelectRoom,
}: Props) {
  const quantities = [...new Set(statuses.map((s) => s.quantity))].sort(
    (a, b) => quantityRank(a) - quantityRank(b),
  )
  const stale = statuses.filter((s) => s.stale).length
  const reference = updatedAt ?? new Date(0)

  return (
    <section className="card">
      <div className="card-header">
        <h2>Sensor status</h2>
        <span className={stale ? 'pill warning' : 'pill ok'}>
          {stale ? `${stale} of ${statuses.length} stale` : `All ${statuses.length} reporting`}
        </span>
      </div>

      {statuses.length === 0 ? (
        <p className="placeholder">No sensor has reported yet.</p>
      ) : (
        <div className="table-scroll">
          <table className="status-table">
            <thead>
              <tr>
                <th scope="col">Room</th>
                {quantities.map((q) => (
                  <th scope="col" key={q}>
                    {quantityLabel(q)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rooms.map((room) => (
                <tr key={room.id} className={room.id === selectedRoom ? 'selected' : undefined}>
                  <th scope="row">
                    <button
                      type="button"
                      className="link"
                      onClick={() => onSelectRoom(room.id)}
                      aria-pressed={room.id === selectedRoom}
                    >
                      {room.name}
                    </button>
                  </th>
                  {quantities.map((q) => {
                    const status = statuses.find((s) => s.roomId === room.id && s.quantity === q)
                    if (!status) {
                      return (
                        <td key={q} className="cell none">
                          —
                        </td>
                      )
                    }
                    return (
                      <td key={q} className={status.stale ? 'cell stale' : 'cell ok'}>
                        <span className="dot" aria-hidden="true" />
                        {status.stale ? 'Stale' : 'OK'}
                        <span className="age">{formatAge(status.lastSeenAt, reference)}</span>
                      </td>
                    )
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
