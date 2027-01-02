import { useEffect, useState } from 'react'
import { ApiDocsPage } from './pages/ApiDocsPage'
import { FindRoomPage } from './pages/FindRoomPage'
import { RoomsNowPage } from './pages/RoomsNowPage'

// Tabs are kept in the URL hash (#/rooms), so a tab can be linked and the back button works, without a router.
const TABS = [
  { id: 'find', label: 'Find a room', Page: FindRoomPage },
  { id: 'rooms', label: 'Rooms now', Page: RoomsNowPage },
  { id: 'api', label: 'API docs', Page: ApiDocsPage },
] as const

type TabId = (typeof TABS)[number]['id']

function tabFromHash(): TabId {
  const id = window.location.hash.replace(/^#\/?/, '')
  return TABS.find((t) => t.id === id)?.id ?? 'find'
}

export default function App() {
  const [tab, setTab] = useState<TabId>(tabFromHash)

  useEffect(() => {
    const onHash = () => setTab(tabFromHash())
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])

  const { Page } = TABS.find((t) => t.id === tab)!
  return (
    <>
      <nav className="topbar" aria-label="Main">
        <span className="brand">RoomRank</span>
        <ul>
          {TABS.map((t) => (
            <li key={t.id}>
              <a href={`#/${t.id}`} aria-current={t.id === tab ? 'page' : undefined}>
                {t.label}
              </a>
            </li>
          ))}
        </ul>
      </nav>
      <Page />
    </>
  )
}
