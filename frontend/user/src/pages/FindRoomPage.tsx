import { useCallback, useEffect, useMemo, useState } from 'react'
import type { Profile, Quantity, RoomScore } from '../api/client'
import { PreferencesPanel } from '../components/PreferencesPanel'
import { RankingResults } from '../components/RankingResults'
import { RoomDetail } from '../components/RoomDetail'
import { useRanking } from '../hooks/useRanking'
import { useRankingInputs } from '../hooks/useRankingInputs'
import {
  customWindowProblem,
  DEFAULT_PREFERENCES,
  toRankingQuery,
  type Preferences,
} from '../ranking/preferences'

// The ranking is shown straight away with the defaults (NFR6: a ranking in at most 3 interactions), and
// follows every change to the preferences without a submit button.
export function FindRoomPage() {
  const inputs = useRankingInputs()
  const [prefs, setPrefs] = useState<Preferences>(DEFAULT_PREFERENCES)
  const [presetId, setPresetId] = useState<string | null>(null)
  const [openRoomId, setOpenRoomId] = useState<string | null>(null)
  // Once a minute: refetch the live ranking, and recompute relative windows ("next 3 hours") from the new now.
  const [minute, setMinute] = useState(0)
  useEffect(() => {
    const timer = setInterval(() => setMinute((m) => m + 1), 60_000)
    return () => clearInterval(timer)
  }, [])

  // Rebuilt only when the preferences change, so a relative window ("next 3 hours") starts at the change.
  const { query, windowProblem } = useMemo(() => {
    const now = new Date()
    return {
      query: inputs.loading ? null : toRankingQuery(prefs, inputs.criteria, now).toString(),
      windowProblem: customWindowProblem(prefs, now),
    }
    // `minute` is a dependency on purpose: the window is measured from the current time.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [prefs, inputs.loading, inputs.criteria, minute])
  const { ranking, loading, error, refresh } = useRanking(query, minute)

  // The profiles this ranking used: the user's changes where valid, otherwise the defaults.
  const profiles = useMemo(() => {
    const map: Partial<Record<Quantity, Profile>> = {}
    inputs.criteria.forEach((c) => (map[c.name] = prefs.profiles[c.name] ?? c.profile))
    return map
  }, [inputs.criteria, prefs.profiles])

  const openRoom = ranking?.rooms.find((r) => r.room.id === openRoomId)
  const closeRoom = useCallback(() => setOpenRoomId(null), [])

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <h1>Find a room</h1>
          <p className="subtitle">
            Free rooms ranked by how well they suit you. Change any setting and the list updates
            straight away.
          </p>
        </div>
      </header>

      {inputs.error && (
        <div className="banner" role="alert">
          {inputs.error}
        </div>
      )}

      <div className="find-layout">
        {inputs.loading ? (
          <p className="placeholder">Loading…</p>
        ) : (
          <PreferencesPanel
            prefs={prefs}
            onChange={setPrefs}
            criteria={inputs.criteria}
            facilityTypes={inputs.facilityTypes}
            maxSeats={inputs.maxSeats}
            ranking={ranking}
            presetId={presetId}
            onPreset={setPresetId}
            windowProblem={windowProblem}
          />
        )}
        <RankingResults
          ranking={ranking}
          loading={loading}
          error={error}
          onRefresh={refresh}
          profiles={profiles}
          onOpenRoom={(r: RoomScore) => setOpenRoomId(r.room.id)}
        />
      </div>

      {openRoom && <RoomDetail score={openRoom} profiles={profiles} onClose={closeRoom} />}
    </div>
  )
}
