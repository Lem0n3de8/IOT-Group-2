import { useId, useState } from 'react'
import type { Criterion, Profile, Quantity, Ranking } from '../api/client'
import { facilityLabel, QUANTITY_LABEL } from '../labels'
import {
  applyPreset,
  criterionPairs,
  DEFAULT_PREFERENCES,
  describeSlider,
  isProfileOrdered,
  pairKey,
  PRESETS,
  sameProfile,
  SLOT_CHOICES,
  DEFAULT_FROM_TIME,
  DEFAULT_RATING,
  DEFAULT_TO_TIME,
  joinLocal,
  splitLocal,
  setRating,
  type Preferences,
  type Rating,
  type WindowChoice,
} from '../ranking/preferences'
import { EDITOR_UNIT } from '../readings'
import { ProfileChart } from './ProfileChart'

interface Props {
  prefs: Preferences
  onChange: (prefs: Preferences) => void
  criteria: Criterion[]
  facilityTypes: string[]
  maxSeats: number
  /** Latest ranking, for the weights and the consistency ratio the Pi derived from the comparisons. */
  ranking?: Ranking
  presetId: string | null
  onPreset: (id: string | null) => void
  /** Set when the custom time window cannot be used; the ranking then uses the default window. */
  windowProblem?: string | null
}

const WINDOW_LABEL: Record<WindowChoice, string> = {
  '3h': 'Next 3 hours',
  '12h': 'Next 12 hours',
  '48h': 'Next 2 days',
  '7d': 'Next 7 days',
  '14d': 'Next 14 days',
  custom: 'Choose dates…',
}

export function PreferencesPanel(props: Props) {
  const { prefs, onChange, criteria, presetId, onPreset } = props
  const names = criteria.map((c) => c.name)
  // Any manual edit means the settings no longer match the preset button that was pressed.
  const update = (patch: Partial<Preferences>) => {
    onPreset(null)
    onChange({ ...prefs, ...patch })
  }

  return (
    <form
      className="prefs"
      onSubmit={(e) => e.preventDefault()}
      aria-label="Your needs and preferences"
    >
      <section className="prefs-section">
        <h2>Start from</h2>
        <div className="preset-row" role="group" aria-label="Presets">
          {PRESETS.map((p) => (
            <button
              key={p.id}
              type="button"
              className="chip"
              aria-pressed={presetId === p.id}
              title={p.description}
              onClick={() => {
                onChange(applyPreset(prefs, p, names))
                onPreset(p.id)
              }}
            >
              {p.label}
            </button>
          ))}
        </div>
        {presetId && <p className="hint">{PRESETS.find((p) => p.id === presetId)?.description}</p>}
      </section>

      <NeedsSection {...props} update={update} />
      <WhenSection prefs={prefs} update={update} problem={props.windowProblem} />
      <ImportanceSection {...props} names={names} update={update} />
      <ProfileSection prefs={prefs} criteria={criteria} update={update} />

      <button
        type="button"
        className="link-button"
        onClick={() => {
          onPreset(null)
          onChange(DEFAULT_PREFERENCES)
        }}
      >
        Reset everything to the defaults
      </button>
    </form>
  )
}

type Update = (patch: Partial<Preferences>) => void

function NeedsSection({ prefs, facilityTypes, maxSeats, update }: Props & { update: Update }) {
  const seatsId = useId()
  const toggle = (type: string, on: boolean) =>
    update({
      facilities: on ? [...prefs.facilities, type] : prefs.facilities.filter((f) => f !== type),
    })
  return (
    <section className="prefs-section">
      <h2>What you need</h2>
      <fieldset className="checks">
        <legend className="sr-only">Facilities</legend>
        {facilityTypes.map((type) => (
          <label key={type} className="check">
            <input
              type="checkbox"
              checked={prefs.facilities.includes(type)}
              onChange={(e) => toggle(type, e.target.checked)}
            />
            {facilityLabel(type)}
          </label>
        ))}
        <label className="check">
          <input
            type="checkbox"
            checked={prefs.accessible}
            onChange={(e) => update({ accessible: e.target.checked })}
          />
          Accessible room
        </label>
      </fieldset>
      <label className="field" htmlFor={seatsId}>
        <span>At least … seats</span>
        <input
          id={seatsId}
          type="number"
          inputMode="numeric"
          min={1}
          max={maxSeats || undefined}
          placeholder="Any"
          value={prefs.minSeats ?? ''}
          onChange={(e) => {
            const n = parseInt(e.target.value, 10)
            update({ minSeats: Number.isFinite(n) && n > 0 ? n : null })
          }}
        />
      </label>
    </section>
  )
}

function WhenSection({
  prefs,
  update,
  problem,
}: {
  prefs: Preferences
  update: Update
  problem?: string | null
}) {
  const windowId = useId()
  const slotId = useId()
  return (
    <section className="prefs-section">
      <h2>When</h2>
      <div className="field-row">
        <label className="field" htmlFor={windowId}>
          <span>Within</span>
          <select
            id={windowId}
            value={prefs.window}
            onChange={(e) => update({ window: e.target.value as WindowChoice })}
          >
            {(Object.keys(WINDOW_LABEL) as WindowChoice[]).map((w) => (
              <option key={w} value={w}>
                {WINDOW_LABEL[w]}
              </option>
            ))}
          </select>
        </label>
        <label className="field" htmlFor={slotId}>
          <span>For</span>
          <select
            id={slotId}
            value={prefs.slotMinutes}
            onChange={(e) => update({ slotMinutes: Number(e.target.value) })}
          >
            {SLOT_CHOICES.map((m) => (
              <option key={m} value={m}>
                {m < 60 ? `${m} min` : `${m / 60} h`.replace('.5 h', ' h 30')}
              </option>
            ))}
          </select>
        </label>
      </div>
      {prefs.window === 'custom' && (
        <div className="date-range">
          <DateTimeField
            label="From"
            value={prefs.customFrom}
            defaultTime={DEFAULT_FROM_TIME}
            onChange={(v) => update({ customFrom: v })}
          />
          <DateTimeField
            label="To"
            value={prefs.customTo}
            defaultTime={DEFAULT_TO_TIME}
            onChange={(v) => update({ customTo: v })}
          />
          <p className="hint">Times are in Luxembourg time.</p>
        </div>
      )}
      {problem && (
        <p className="card-message error" role="alert">
          {problem} Until then the ranking uses the next 2 days.
        </p>
      )}
    </section>
  )
}

/**
 * A date and a time as two inputs. One combined date-and-time input reports nothing until both parts are filled,
 * which silently ignored a date picked without a time; here the time is pre-filled as soon as a date is chosen.
 */
function DateTimeField({
  label,
  value,
  defaultTime,
  onChange,
}: {
  label: string
  value: string
  defaultTime: string
  onChange: (value: string) => void
}) {
  const id = useId()
  const { date, time } = splitLocal(value)
  return (
    <div className="field datetime" role="group" aria-labelledby={id}>
      <span id={id}>{label}</span>
      <div className="datetime-inputs">
        <input
          type="date"
          aria-label={`${label} date`}
          value={date}
          onChange={(e) => onChange(joinLocal(e.target.value, time, defaultTime))}
        />
        <input
          type="time"
          aria-label={`${label} time`}
          value={date ? time || defaultTime : ''}
          disabled={!date}
          onChange={(e) => onChange(joinLocal(date, e.target.value, defaultTime))}
        />
      </div>
    </div>
  )
}

const RATING_LABEL: Record<Rating, string> = {
  1: 'Not important',
  2: 'A little',
  3: 'Normal',
  4: 'Very',
  5: 'Essential',
}
const RATINGS: Rating[] = [1, 2, 3, 4, 5]

function ImportanceSection({
  prefs,
  onChange,
  onPreset,
  criteria,
  names,
  ranking,
  update,
}: Props & { names: Quantity[]; update: Update }) {
  const pairs = criterionPairs(names)
  const changed = pairs.filter(([a, b]) => (prefs.comparisons[pairKey(a, b)] ?? 0) !== 0).length
  const cr = ranking?.consistencyRatio ?? 0
  const weights = ranking?.weights ?? {}
  const custom = prefs.ratings === null // pairs edited directly under Advanced
  return (
    <section className="prefs-section">
      <h2>What matters most to you</h2>

      {custom ? (
        <p className="hint">
          You set the comparisons by hand (below).{' '}
          <button
            type="button"
            className="link-button"
            onClick={() => update({ ratings: {}, comparisons: {} })}
          >
            Go back to simple ratings
          </button>
        </p>
      ) : (
        <div className="ratings">
          {criteria.map((c) => {
            const current = prefs.ratings?.[c.name] ?? DEFAULT_RATING
            return (
              <div
                key={c.name}
                className="rating-row"
                role="radiogroup"
                aria-label={QUANTITY_LABEL[c.name]}
              >
                <span className="rating-name">{QUANTITY_LABEL[c.name]}</span>
                <div
                  className="segmented"
                  // Arrow keys move the rating, like any radio group; only the chosen step is a Tab stop.
                  onKeyDown={(e) => {
                    const keys: Record<string, number> = {
                      ArrowRight: 1,
                      ArrowUp: 1,
                      ArrowLeft: -1,
                      ArrowDown: -1,
                    }
                    const step = keys[e.key]
                    if (!step) return
                    e.preventDefault()
                    const next = Math.max(1, Math.min(5, current + step)) as Rating
                    if (next === current) return
                    onPreset(null)
                    onChange(setRating(prefs, c.name, next, names))
                    e.currentTarget.querySelectorAll('button')[next - 1]?.focus()
                  }}
                >
                  {RATINGS.map((r) => (
                    <button
                      key={r}
                      type="button"
                      role="radio"
                      tabIndex={current === r ? 0 : -1}
                      aria-checked={current === r}
                      aria-label={RATING_LABEL[r]}
                      title={RATING_LABEL[r]}
                      className={r <= current ? 'seg on' : 'seg'}
                      onClick={() => {
                        onPreset(null)
                        onChange(setRating(prefs, c.name, r, names))
                      }}
                    />
                  ))}
                </div>
                <span className="rating-word">{RATING_LABEL[current]}</span>
              </div>
            )
          })}
        </div>
      )}

      <div className="weights" aria-live="polite">
        <h3>How the ranking weighs them</h3>
        {criteria.map((c) => (
          <div key={c.name} className="weight-row">
            <span>{QUANTITY_LABEL[c.name]}</span>
            <span className="bar">
              <span style={{ width: `${(weights[c.name] ?? 0) * 100}%` }} />
            </span>
            <span className="num">{Math.round((weights[c.name] ?? 0) * 100)}%</span>
          </div>
        ))}
        {cr > 0.1 && (
          <p className="card-message warning" role="status">
            Some comparisons contradict each other (consistency {cr.toFixed(2)}, should be under
            0.10), so these weights may not mean what you intended.
          </p>
        )}
        <button
          type="button"
          className="small"
          onClick={() => update({ comparisons: {}, ratings: {} })}
        >
          Set all equal
        </button>
      </div>

      <details className="advanced" open={custom || undefined}>
        <summary>
          Advanced: compare each pair (Saaty scale){' '}
          <span className="summary-note">
            {changed === 0 ? 'all equal' : `${changed} of ${pairs.length} set`}
          </span>
        </summary>
        <p className="hint">
          Move each slider towards the criterion that matters more to you, from equal to 9×. The
          simple ratings above fill these in for you.
        </p>
        <ul className="pairs">
          {pairs.map(([a, b]) => {
            const key = pairKey(a, b)
            const value = prefs.comparisons[key] ?? 0
            const la = QUANTITY_LABEL[a]
            const lb = QUANTITY_LABEL[b]
            return (
              <li key={key} className="pair">
                <div className="pair-labels" aria-hidden="true">
                  <span>{la}</span>
                  <span>{lb}</span>
                </div>
                <input
                  type="range"
                  min={-8}
                  max={8}
                  step={1}
                  // The slider runs from A (left) to B (right); the stored value is positive when A matters more.
                  value={-value}
                  aria-label={`${la} versus ${lb}`}
                  aria-valuetext={describeSlider(value, la, lb)}
                  onChange={(e) =>
                    update({
                      ratings: null,
                      comparisons: { ...prefs.comparisons, [key]: -Number(e.target.value) },
                    })
                  }
                />
                <p className="pair-text">{describeSlider(value, la, lb)}</p>
              </li>
            )
          })}
        </ul>
      </details>
    </section>
  )
}

const PROFILE_FIELDS: { key: keyof Profile; label: string; full: string }[] = [
  { key: 'a', label: 'Too low', full: 'Not suitable at all below' },
  { key: 'b', label: 'Ideal from', full: 'Fully suitable from' },
  { key: 'c', label: 'Ideal to', full: 'Fully suitable up to' },
  { key: 'd', label: 'Too high', full: 'Not suitable at all above' },
]

function ProfileSection({
  prefs,
  criteria,
  update,
}: {
  prefs: Preferences
  criteria: Criterion[]
  update: Update
}) {
  // Temperature first: it is the one users most often want to change (US5).
  const ordered = [...criteria].sort(
    (x, y) => Number(y.name === 'temperature') - Number(x.name === 'temperature'),
  )
  const changed = Object.keys(prefs.profiles).length
  // Only temperature (and anything already changed) is shown until the user asks for the rest.
  const [showAll, setShowAll] = useState(false)
  const visible = showAll
    ? ordered
    : ordered.filter((c) => c.name === 'temperature' || prefs.profiles[c.name])
  const hidden = ordered.length - visible.length
  const setProfile = (name: Quantity, profile: Profile | undefined) => {
    const profiles = { ...prefs.profiles }
    const fallback = criteria.find((c) => c.name === name)?.profile
    if (profile && !(fallback && sameProfile(profile, fallback))) profiles[name] = profile
    else delete profiles[name]
    update({ profiles })
  }
  return (
    <section className="prefs-section">
      <div className="section-title">
        <h2>Desired conditions</h2>
        <span className="summary-note">{changed === 0 ? 'Defaults' : `${changed} changed`}</span>
      </div>
      <p className="hint">
        Set the range you are comfortable with. Leave a box empty for no limit on that side. Your
        changes apply to this search only.
      </p>
      {visible.map((c) => {
        const profile = prefs.profiles[c.name] ?? c.profile
        const ordered = isProfileOrdered(profile)
        return (
          <fieldset key={c.name} className="profile">
            <legend>
              {QUANTITY_LABEL[c.name]}{' '}
              <span className="unit">({EDITOR_UNIT[c.name] ?? c.unit})</span>
            </legend>
            <div className="profile-fields">
              {PROFILE_FIELDS.map(({ key, label, full }) => (
                <label key={key} className="field compact" title={full}>
                  <span aria-hidden="true">{label}</span>
                  <span className="sr-only">{full}</span>
                  <input
                    type="number"
                    step="any"
                    inputMode="decimal"
                    placeholder="no limit"
                    value={profile[key] ?? ''}
                    aria-invalid={!ordered}
                    onChange={(e) => {
                      const v = e.target.value === '' ? null : Number(e.target.value)
                      setProfile(c.name, { ...profile, [key]: v })
                    }}
                  />
                </label>
              ))}
            </div>
            <ProfileChart profile={profile} unit={EDITOR_UNIT[c.name] ?? c.unit} />
            {!ordered && (
              <p className="card-message error" role="alert">
                The four values must go up from left to right. Until then the default is used.
              </p>
            )}
            {prefs.profiles[c.name] && (
              <button
                type="button"
                className="link-button"
                onClick={() => setProfile(c.name, undefined)}
              >
                Back to the default
              </button>
            )}
          </fieldset>
        )
      })}
      {(hidden > 0 || showAll) && (
        <button type="button" className="link-button more" onClick={() => setShowAll(!showAll)}>
          {showAll ? 'Show fewer conditions' : `Show ${hidden} more conditions`}
        </button>
      )}
    </section>
  )
}
