import { RoomCard } from '../components/RoomCard'
import { useRoomReadings } from '../hooks/useRoomReadings'

export function RoomsNowPage() {
  const { rooms, loading, error, lastUpdated, refresh } = useRoomReadings()

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <h1>Rooms right now</h1>
          <p className="subtitle">Live conditions from each room's sensors</p>
        </div>
        <div className="status">
          {lastUpdated && (
            <span className="updated">
              Updated {lastUpdated.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
            </span>
          )}
          <button type="button" onClick={refresh}>
            Refresh
          </button>
        </div>
      </header>

      {error && (
        <div className="banner" role="alert">
          {error}
          {rooms.length > 0 && ' The values below may be out of date.'}
        </div>
      )}

      {loading && <p className="placeholder">Loading rooms…</p>}
      {!loading && !error && rooms.length === 0 && (
        <p className="placeholder">No rooms are known yet.</p>
      )}

      <main className="grid">
        {rooms.map((entry) => (
          <RoomCard key={entry.room.id} {...entry} />
        ))}
      </main>
    </div>
  )
}
