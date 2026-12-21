// @vitest-environment jsdom
import { act, renderHook, waitFor } from '@testing-library/react'
import type { ReactNode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api, setAuthToken } from '../api/client'
import { useSession } from './context'
import { SessionProvider } from './SessionProvider'

const fetchMock = vi.fn<typeof fetch>()
const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

const wrapper = ({ children }: { children: ReactNode }) => (
  <SessionProvider>{children}</SessionProvider>
)
const renderSession = () => renderHook(() => useSession(), { wrapper })

beforeEach(() => vi.stubGlobal('fetch', fetchMock))
afterEach(() => {
  fetchMock.mockReset()
  vi.unstubAllGlobals()
  setAuthToken(null)
})

describe('login', () => {
  it('opens a demo session without a token while the Pi has no admin account (501)', async () => {
    fetchMock.mockImplementation(async () =>
      json(501, { code: 'not_implemented', message: 'planned' }),
    )
    const { result } = renderSession()

    await act(() => result.current.login('admin', ''))
    expect(result.current.session).toMatchObject({ username: 'admin', demo: true })

    fetchMock.mockImplementation(async () => json(200, []))
    await api.rooms()
    const headers = new Headers(fetchMock.mock.calls.at(-1)![1]?.headers)
    expect(headers.has('Authorization')).toBe(false)
  })

  it('keeps the token from a real login and sends it with every request', async () => {
    const expiresAt = new Date(Date.now() + 3600_000).toISOString()
    fetchMock.mockImplementation(async () => json(200, { token: 'jwt-token', expiresAt }))
    const { result } = renderSession()

    await act(() => result.current.login('admin', 'secret'))
    expect(result.current.session).toMatchObject({ username: 'admin', demo: false })

    fetchMock.mockImplementation(async () => json(200, []))
    await api.rooms()
    const headers = new Headers(fetchMock.mock.calls.at(-1)![1]?.headers)
    expect(headers.get('Authorization')).toBe('Bearer jwt-token')
  })

  it('says the credentials are wrong on 401, without telling which one', async () => {
    fetchMock.mockImplementation(async () =>
      json(401, { code: 'unauthorized', message: 'invalid credentials' }),
    )
    const { result } = renderSession()

    await expect(result.current.login('admin', 'wrong')).rejects.toThrow(
      'Wrong username or password.',
    )
    expect(result.current.session).toBeNull()
  })

  it('asks to wait after too many attempts (429)', async () => {
    fetchMock.mockImplementation(async () =>
      json(429, { code: 'too_many_attempts', message: 'slow down' }),
    )
    const { result } = renderSession()

    await expect(result.current.login('admin', 'x')).rejects.toThrow('Too many attempts')
  })

  it('asks for both fields when the Pi rejects an empty password (400)', async () => {
    fetchMock.mockImplementation(async () =>
      json(400, { code: 'invalid_parameter', message: 'body.password: too short' }),
    )
    const { result } = renderSession()

    await expect(result.current.login('admin', '')).rejects.toThrow(
      'Enter a username and a password.',
    )
  })
})

describe('end of a session', () => {
  it('returns to the login screen when a protected route rejects the token', async () => {
    const expiresAt = new Date(Date.now() + 3600_000).toISOString()
    fetchMock.mockImplementation(async () => json(200, { token: 'jwt-token', expiresAt }))
    const { result } = renderSession()
    await act(() => result.current.login('admin', 'secret'))

    fetchMock.mockImplementation(async () =>
      json(401, { code: 'unauthorized', message: 'expired' }),
    )
    await act(async () => {
      await api.sensorStatus().catch(() => {})
    })

    expect(result.current.session).toBeNull()
    expect(result.current.notice).toMatch(/log in again/)
  })

  it('logs out when the token expires, since there is no refresh route', async () => {
    const expiresAt = new Date(Date.now() + 50).toISOString()
    fetchMock.mockImplementation(async () => json(200, { token: 'jwt-token', expiresAt }))
    const { result } = renderSession()
    await act(() => result.current.login('admin', 'secret'))
    expect(result.current.session).not.toBeNull()

    await waitFor(() => expect(result.current.session).toBeNull())
    expect(result.current.notice).toMatch(/expired/)
  })
})
