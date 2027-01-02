// Typed calls to the Pi service. Types come from src/api/schema.d.ts, generated from
// pi/openapi.yaml with `npm run gen:api`: rerun it whenever the contract changes.
import type { components } from './schema'

export type Room = components['schemas']['Room']
export type LatestReading = components['schemas']['LatestReading']
export type Quantity = components['schemas']['Quantity']
export type Facility = components['schemas']['Facility']
export type Criterion = components['schemas']['Criterion']
export type Profile = components['schemas']['Profile']
export type Ranking = components['schemas']['Ranking']
export type RoomScore = components['schemas']['RoomScore']
export type Contribution = components['schemas']['Contribution']
export type ExcludedRoom = components['schemas']['ExcludedRoom']
export type ReadingSeries = components['schemas']['ReadingSeries']
export type CalendarEvent = components['schemas']['CalendarEvent']

// Empty means "same origin": the dev server (and later the Pi's proxy) forwards /api.
const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? ''

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(`${BASE_URL}${path}`, { signal })
  // 502-504 come from the proxy in front of the Pi when the service itself is down.
  if (response.status >= 502 && response.status <= 504) {
    throw new ApiError(
      response.status,
      'The room data is not available right now. Please try again in a moment.',
    )
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    throw new ApiError(
      response.status,
      body?.message ?? `${response.status} ${response.statusText}`,
    )
  }
  return (await response.json()) as T
}

export function getRooms(signal?: AbortSignal): Promise<Room[]> {
  return getJson<Room[]>('/api/v1/rooms', signal)
}

export function getRoomFacilities(roomId: string, signal?: AbortSignal): Promise<Facility[]> {
  return getJson<Facility[]>(`/api/v1/rooms/${encodeURIComponent(roomId)}/facilities`, signal)
}

export function getCriteria(signal?: AbortSignal): Promise<Criterion[]> {
  return getJson<Criterion[]>('/api/v1/criteria', signal)
}

/** REST API 2. The query is built from the user's preferences by `toRankingQuery`. */
export function getRanking(query: URLSearchParams, signal?: AbortSignal): Promise<Ranking> {
  const qs = query.toString()
  return getJson<Ranking>(`/api/v1/ranking${qs ? `?${qs}` : ''}`, signal)
}

export function getLatestReadings(roomId: string, signal?: AbortSignal): Promise<LatestReading[]> {
  return getJson<LatestReading[]>(
    `/api/v1/rooms/${encodeURIComponent(roomId)}/readings/latest`,
    signal,
  )
}

const roomPath = (roomId: string) => `/api/v1/rooms/${encodeURIComponent(roomId)}`

/** All quantities of a room between two instants, averaged into buckets (for the small charts). */
export function getReadingHistory(
  roomId: string,
  from: Date,
  to: Date,
  bucketMinutes: number,
  signal?: AbortSignal,
): Promise<ReadingSeries[]> {
  const q = new URLSearchParams({
    from: from.toISOString(),
    to: to.toISOString(),
    bucketMinutes: String(bucketMinutes),
  })
  return getJson<ReadingSeries[]>(`${roomPath(roomId)}/readings?${q}`, signal)
}

/** Bookings of a room between two instants. */
export function getRoomEvents(
  roomId: string,
  from: Date,
  to: Date,
  signal?: AbortSignal,
): Promise<CalendarEvent[]> {
  const q = new URLSearchParams({ from: from.toISOString(), to: to.toISOString() })
  return getJson<CalendarEvent[]>(`${roomPath(roomId)}/events?${q}`, signal)
}
