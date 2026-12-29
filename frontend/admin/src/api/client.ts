// Typed calls to the Pi service (API 1 and auth). Types come from src/api/schema.d.ts, generated from
// pi/openapi.yaml with `npm run gen:api`: rerun it whenever the contract changes.
import type { components, paths } from './schema'

export type Room = components['schemas']['Room']
export type Quantity = components['schemas']['Quantity']
export type SensorStatus = components['schemas']['SensorStatus']
export type ReadingSeries = components['schemas']['ReadingSeries']
export type SensorGap = components['schemas']['SensorGap']
export type Facility = components['schemas']['Facility']
export type CalendarEvent = components['schemas']['CalendarEvent']
export type LoginResult =
  paths['/api/v1/auth/login']['post']['responses']['200']['content']['application/json']

// Empty means "same origin": the dev server (and later the Pi's proxy) forwards /api.
const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? ''

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

// The token lives in memory only (decision #7): a page reload means logging in again.
let authToken: string | null = null
let onUnauthorized: (() => void) | null = null

export function setAuthToken(token: string | null) {
  authToken = token
}

/** Called when a protected route answers 401 while we hold a token (expired or revoked). */
export function setUnauthorizedHandler(handler: (() => void) | null) {
  onUnauthorized = handler
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  if (authToken) headers.set('Authorization', `Bearer ${authToken}`)
  const response = await fetch(`${BASE_URL}${path}`, { ...init, headers })
  // 502-504 come from the proxy in front of the Pi when the service itself is down.
  if (response.status >= 502 && response.status <= 504) {
    throw new ApiError(response.status, 'Cannot reach the Pi service. Is it running?')
  }
  if (!response.ok) {
    if (response.status === 401 && authToken && !path.startsWith('/api/v1/auth/')) {
      onUnauthorized?.()
    }
    const body = await response.json().catch(() => null)
    throw new ApiError(
      response.status,
      body?.message ?? `${response.status} ${response.statusText}`,
    )
  }
  return (await response.json()) as T
}

function get<T>(path: string, params: Record<string, string | number> = {}, signal?: AbortSignal) {
  const query = new URLSearchParams(
    Object.entries(params).map(([key, value]) => [key, String(value)]),
  ).toString()
  return request<T>(query ? `${path}?${query}` : path, { signal })
}

const room = (roomId: string) => `/api/v1/rooms/${encodeURIComponent(roomId)}`
// The contract wants ISO 8601 in UTC; whole seconds are enough and keep the URLs readable.
const iso = (date: Date) => date.toISOString().replace(/\.\d{3}Z$/, 'Z')

export const api = {
  rooms: (signal?: AbortSignal) => get<Room[]>('/api/v1/rooms', {}, signal),

  sensorStatus: (signal?: AbortSignal) => get<SensorStatus[]>('/api/v1/sensors/status', {}, signal),

  readings: (roomId: string, from: Date, to: Date, bucketMinutes: number, signal?: AbortSignal) =>
    get<ReadingSeries[]>(
      `${room(roomId)}/readings`,
      { from: iso(from), to: iso(to), bucketMinutes },
      signal,
    ),

  gaps: (roomId: string, from: Date, to: Date, signal?: AbortSignal) =>
    get<SensorGap[]>(`${room(roomId)}/gaps`, { from: iso(from), to: iso(to) }, signal),

  facilities: (roomId: string, signal?: AbortSignal) =>
    get<Facility[]>(`${room(roomId)}/facilities`, {}, signal),

  events: (roomId: string, from: Date, to: Date, signal?: AbortSignal) =>
    get<CalendarEvent[]>(`${room(roomId)}/events`, { from: iso(from), to: iso(to) }, signal),

  login: (username: string, password: string) =>
    request<LoginResult>('/api/v1/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password }),
    }),
}

export function messageOf(err: unknown): string {
  if (err instanceof TypeError) return 'Cannot reach the Pi service. Is it running?'
  return err instanceof Error ? err.message : String(err)
}
