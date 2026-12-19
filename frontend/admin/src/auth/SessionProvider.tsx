import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { ApiError, api, setAuthToken, setUnauthorizedHandler } from '../api/client'
import { SessionContext, type Session } from './context'

// Login follows decision #7: the Pi issues a short-lived JWT, kept in memory only. Until the Pi's
// login route exists (#45) it answers 501, and any username opens a local demo session instead.
export function SessionProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(null)
  const [notice, setNotice] = useState<string>()

  const logout = useCallback((reason?: string) => {
    setAuthToken(null)
    setSession(null)
    setNotice(reason)
  }, [])

  const login = useCallback(async (username: string, password: string) => {
    try {
      const result = await api.login(username, password)
      setAuthToken(result.token)
      setSession({ username, demo: false, expiresAt: new Date(result.expiresAt) })
    } catch (err) {
      if (err instanceof ApiError && err.status === 501) {
        setAuthToken(null)
        setSession({ username, demo: true })
      } else if (err instanceof ApiError && err.status === 401) {
        throw new Error('Wrong username or password.', { cause: err })
      } else if (err instanceof ApiError && err.status === 429) {
        throw new Error('Too many attempts. Wait a minute and try again.', { cause: err })
      } else {
        throw err
      }
    }
    setNotice(undefined)
  }, [])

  // A protected route answered 401: the token expired or the Pi's secret changed.
  useEffect(() => {
    setUnauthorizedHandler(() => logout('Your session has ended. Please log in again.'))
    return () => setUnauthorizedHandler(null)
  }, [logout])

  // Tokens have no refresh route (#7): end the session when the token expires.
  useEffect(() => {
    if (!session?.expiresAt) return
    const timer = setTimeout(
      () => logout('Your session has expired. Please log in again.'),
      Math.max(0, session.expiresAt.getTime() - Date.now()),
    )
    return () => clearTimeout(timer)
  }, [session, logout])

  const value = useMemo(
    () => ({ session, notice, login, logout }),
    [session, notice, login, logout],
  )
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>
}
