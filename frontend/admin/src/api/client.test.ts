import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, api, messageOf, setAuthToken, setUnauthorizedHandler } from './client'

const fetchMock = vi.fn<typeof fetch>()

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

beforeEach(() => {
  vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => {
  fetchMock.mockReset()
  vi.unstubAllGlobals()
  setAuthToken(null)
  setUnauthorizedHandler(null)
})

const lastRequest = () => {
  const [url, init] = fetchMock.mock.calls.at(-1)!
  return { url: String(url), headers: new Headers(init?.headers) }
}

describe('requests', () => {
  it('sends the token as a bearer header once logged in', async () => {
    fetchMock.mockImplementation(async () => json(200, []))
    await api.sensorStatus()
    expect(lastRequest().headers.has('Authorization')).toBe(false)

    setAuthToken('abc.def.ghi')
    await api.sensorStatus()
    expect(lastRequest().headers.get('Authorization')).toBe('Bearer abc.def.ghi')
  })

  it('asks for readings in UTC, whole seconds, with the bucket size', async () => {
    fetchMock.mockImplementation(async () => json(200, []))
    await api.readings(
      'Room 1',
      new Date('2026-12-19T08:00:00.123Z'),
      new Date('2026-12-19T09:00:00.456Z'),
      5,
    )
    const url = new URL(lastRequest().url, 'http://pi')
    expect(url.pathname).toBe('/api/v1/rooms/Room%201/readings')
    expect(url.searchParams.get('from')).toBe('2026-12-19T08:00:00Z')
    expect(url.searchParams.get('to')).toBe('2026-12-19T09:00:00Z')
    expect(url.searchParams.get('bucketMinutes')).toBe('5')
  })
})

describe('errors', () => {
  it('reports the message of the API error body', async () => {
    fetchMock.mockImplementation(async () =>
      json(400, { code: 'invalid_parameter', message: 'to: too far' }),
    )
    await expect(api.sensorStatus()).rejects.toMatchObject({ status: 400, message: 'to: too far' })
  })

  it('says the Pi is unreachable when the proxy answers 502 to 504', async () => {
    fetchMock.mockImplementation(async () => new Response('', { status: 503 }))
    await expect(api.rooms()).rejects.toThrow('Cannot reach the Pi service')
  })

  it('turns a network failure into a readable message', () => {
    expect(messageOf(new TypeError('Failed to fetch'))).toBe(
      'Cannot reach the Pi service. Is it running?',
    )
  })
})

describe('401 handling (decision #7)', () => {
  it('ends the session when a protected route rejects our token', async () => {
    const onUnauthorized = vi.fn()
    setUnauthorizedHandler(onUnauthorized)
    setAuthToken('expired')
    fetchMock.mockImplementation(async () =>
      json(401, { code: 'unauthorized', message: 'invalid token' }),
    )

    await expect(api.sensorStatus()).rejects.toBeInstanceOf(ApiError)
    expect(onUnauthorized).toHaveBeenCalledOnce()
  })

  it('does not end a session on a failed login attempt', async () => {
    const onUnauthorized = vi.fn()
    setUnauthorizedHandler(onUnauthorized)
    setAuthToken('still-valid')
    fetchMock.mockImplementation(async () =>
      json(401, { code: 'unauthorized', message: 'wrong credentials' }),
    )

    await expect(api.login('admin', 'wrong')).rejects.toMatchObject({ status: 401 })
    expect(onUnauthorized).not.toHaveBeenCalled()
  })

  it('does nothing special without a token (auth still off on the Pi)', async () => {
    const onUnauthorized = vi.fn()
    setUnauthorizedHandler(onUnauthorized)
    fetchMock.mockImplementation(async () =>
      json(401, { code: 'unauthorized', message: 'no token' }),
    )

    await expect(api.sensorStatus()).rejects.toMatchObject({ status: 401 })
    expect(onUnauthorized).not.toHaveBeenCalled()
  })
})
