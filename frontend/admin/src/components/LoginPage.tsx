import { useState, type FormEvent } from 'react'
import { messageOf } from '../api/client'
import { useSession } from '../auth/context'

export function LoginPage() {
  const { login, notice } = useSession()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string>()
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError(undefined)
    try {
      await login(username.trim(), password)
    } catch (err) {
      setError(messageOf(err))
      setBusy(false)
    }
  }

  return (
    <div className="login">
      <form className="card login-card" onSubmit={submit}>
        <h1>RoomRank admin</h1>
        <p className="subtitle">Sensor monitoring for administrators</p>

        {notice && <p className="card-message warning">{notice}</p>}
        {error && (
          <p className="card-message error" role="alert">
            {error}
          </p>
        )}

        <label>
          Username
          <input
            autoComplete="username"
            required
            value={username}
            onChange={(e) => setUsername(e.target.value)}
          />
        </label>
        <label>
          Password
          <input
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </label>
        <button type="submit" className="primary" disabled={busy || !username.trim()}>
          {busy ? 'Logging in…' : 'Log in'}
        </button>
        <p className="hint">
          On a Pi in simulator mode without an admin account, any username opens a demo session.
        </p>
      </form>
    </div>
  )
}
