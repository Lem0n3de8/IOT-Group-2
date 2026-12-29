import { useSession } from './auth/context'
import { Dashboard } from './components/Dashboard'
import { LoginPage } from './components/LoginPage'

export default function App() {
  const { session } = useSession()
  return session ? <Dashboard /> : <LoginPage />
}
