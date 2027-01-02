import { useEffect, useState } from 'react'
import {
  getLatestReadings,
  getReadingHistory,
  getRoomEvents,
  getRoomFacilities,
  type CalendarEvent,
  type Facility,
  type LatestReading,
  type ReadingSeries,
} from '../api/client'

const HISTORY_HOURS = 6
const BUCKET_MINUTES = 15
const BOOKINGS_HOURS = 24

export interface RoomDetail {
  latest: LatestReading[]
  history: ReadingSeries[]
  events: CalendarEvent[]
  facilities: Facility[]
}

interface State {
  roomId?: string
  detail?: RoomDetail
  error?: boolean
}

/** Everything the room panel shows, loaded when a room is opened. Each part that fails is simply left empty. */
export function useRoomDetail(roomId: string | null): {
  detail?: RoomDetail
  loading: boolean
  error: boolean
} {
  const [state, setState] = useState<State>({})

  useEffect(() => {
    if (!roomId) return
    const controller = new AbortController()
    const { signal } = controller
    const now = new Date()
    const since = new Date(now.getTime() - HISTORY_HOURS * 3_600_000)
    const until = new Date(now.getTime() + BOOKINGS_HOURS * 3_600_000)
    const orEmpty = <T>(p: Promise<T[]>) => p.catch((): T[] => [])
    Promise.all([
      getLatestReadings(roomId, signal),
      orEmpty(getReadingHistory(roomId, since, now, BUCKET_MINUTES, signal)),
      orEmpty(getRoomEvents(roomId, now, until, signal)),
      orEmpty(getRoomFacilities(roomId, signal)),
    ])
      .then(([latest, history, events, facilities]) =>
        setState({ roomId, detail: { latest, history, events, facilities } }),
      )
      .catch(() => {
        if (!signal.aborted) setState({ roomId, error: true })
      })
    return () => controller.abort()
  }, [roomId])

  const current = state.roomId === roomId
  return {
    detail: current ? state.detail : undefined,
    loading: !!roomId && !current,
    error: current && !!state.error,
  }
}
