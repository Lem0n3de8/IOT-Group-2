import { useCallback, useEffect, useState } from 'react'
import { getLatestReadings, getRooms, type LatestReading, type Room } from '../api/client'

// The simulator pushes a new sensor round every minute; 30 s keeps the cards close to live.
const REFRESH_MS = 30_000

export interface RoomWithReadings {
  room: Room
  readings: LatestReading[]
  /** Set when this room's readings could not be loaded; the other rooms still show. */
  error?: string
}

interface State {
  rooms: RoomWithReadings[]
  loading: boolean
  /** Set when the room list itself could not be loaded (Pi unreachable). */
  error?: string
  lastUpdated?: Date
}

export function useRoomReadings() {
  const [state, setState] = useState<State>({ rooms: [], loading: true })

  const load = useCallback(async (signal?: AbortSignal) => {
    try {
      const rooms = await getRooms(signal)
      const withReadings = await Promise.all(
        rooms.map(async (room): Promise<RoomWithReadings> => {
          try {
            return { room, readings: await getLatestReadings(room.id, signal) }
          } catch (err) {
            if (signal?.aborted) throw err
            return { room, readings: [], error: messageOf(err) }
          }
        }),
      )
      setState({ rooms: withReadings, loading: false, lastUpdated: new Date() })
    } catch (err) {
      if (signal?.aborted) return
      // Keep the last good values on screen and say that they are no longer updating.
      setState((previous) => ({ ...previous, loading: false, error: messageOf(err) }))
    }
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    load(controller.signal)
    const timer = setInterval(() => load(controller.signal), REFRESH_MS)
    return () => {
      controller.abort()
      clearInterval(timer)
    }
  }, [load])

  return { ...state, refresh: () => load() }
}

function messageOf(err: unknown): string {
  if (err instanceof TypeError) return 'Cannot reach the Pi service. Is it running?'
  return err instanceof Error ? err.message : String(err)
}
