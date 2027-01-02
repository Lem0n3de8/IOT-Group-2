import { useMemo, useState } from 'react'
import { PreferencesPanel } from '../components/PreferencesPanel'
import { RankingResults } from '../components/RankingResults'
import { useRanking } from '../hooks/useRanking'
import { useRankingInputs } from '../hooks/useRankingInputs'
import { DEFAULT_PREFERENCES, toRankingQuery, type Preferences } from '../ranking/preferences'

// The ranking is shown straight away with the defaults (NFR6: a ranking in at most 3 interactions), and
// follows every change to the preferences without a submit button.
export function FindRoomPage() {
  const inputs = useRankingInputs()
  const [prefs, setPrefs] = useState<Preferences>(DEFAULT_PREFERENCES)
  const [presetId, setPresetId] = useState<string | null>(null)

  // Rebuilt only when the preferences change, so a relative window ("next 3 hours") starts at the change.
  const query = useMemo(
    () => (inputs.loading ? null : toRankingQuery(prefs, inputs.criteria).toString()),
    [prefs, inputs.loading, inputs.criteria],
  )
  const { ranking, loading, error, refresh } = useRanking(query)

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
          />
        )}
        <RankingResults ranking={ranking} loading={loading} error={error} onRefresh={refresh} />
      </div>
    </div>
  )
}
