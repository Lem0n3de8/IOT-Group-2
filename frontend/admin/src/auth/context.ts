import { createContext, useContext } from 'react'

export interface Session {
  username: string
  /** True when the Pi has no admin account (simulator mode, 501): the session is local and sends no token. */
  demo: boolean
  expiresAt?: Date
}

export interface SessionContextValue {
  session: Session | null
  /** Why the last session ended, shown on the login screen. */
  notice?: string
  login: (username: string, password: string) => Promise<void>
  logout: (notice?: string) => void
}

export const SessionContext = createContext<SessionContextValue | null>(null)

export function useSession(): SessionContextValue {
  const value = useContext(SessionContext)
  if (!value) throw new Error('useSession must be used inside <SessionProvider>')
  return value
}
