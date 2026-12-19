// Typed calls to the Pi service. Types come from src/api/schema.d.ts, generated from
// pi/openapi.yaml with `npm run gen:api`: rerun it whenever the contract changes.
import type { components } from './schema'

export type Room = components['schemas']['Room']
export type LatestReading = components['schemas']['LatestReading']
export type Quantity = components['schemas']['Quantity']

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
    throw new ApiError(response.status, 'Cannot reach the Pi service. Is it running?')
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

export function getLatestReadings(roomId: string, signal?: AbortSignal): Promise<LatestReading[]> {
  return getJson<LatestReading[]>(
    `/api/v1/rooms/${encodeURIComponent(roomId)}/readings/latest`,
    signal,
  )
}
