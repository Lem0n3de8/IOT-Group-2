import type {
  Contribution,
  ExcludedRoom,
  Profile,
  Quantity,
  Ranking,
  RoomScore,
} from '../api/client'
import { formatPercent, formatSlot, formatTime } from '../format'
import { displayRoomName, EMPTY_REASON, EXCLUSION_REASON, QUANTITY_LABEL } from '../labels'
import { describe, formatReading, shortUnit, showsNumber } from '../readings'

type Profiles = Partial<Record<Quantity, Profile>>

interface Props {
  ranking?: Ranking
  loading: boolean
  error?: string
  onRefresh: () => void
  /** The profiles used for this ranking, to put readings into words (too warm, quiet, …). */
  profiles: Profiles
  onOpenRoom: (score: RoomScore) => void
}

/** Plain word for a contribution, e.g. "Warm" or "Quiet"; the Pi's compliance decides the colour. */
function wordFor(c: Contribution, profiles: Profiles) {
  return describe(c.criterion, c.value, profiles[c.criterion], c.compliance)
}

export function RankingResults({
  ranking,
  loading,
  error,
  onRefresh,
  profiles,
  onOpenRoom,
}: Props) {
  return (
    <section className="results" aria-labelledby="results-title" aria-busy={loading}>
      <header className="results-header">
        <div>
          <h2 id="results-title">Best rooms for you</h2>
          {ranking && (
            <p className="subtitle">
              {ranking.rooms.length === 1 ? '1 room fits' : `${ranking.rooms.length} rooms fit`}
              {' · '}updated {formatTime(ranking.generatedAt)}
              <span className={loading ? 'updating on' : 'updating'} aria-hidden={!loading}>
                {' '}
                · updating…
              </span>
            </p>
          )}
        </div>
        <div className="results-actions">
          <a className="phone-only" href="#preferences">
            Change settings
          </a>
          <button type="button" onClick={onRefresh}>
            Refresh
          </button>
        </div>
      </header>

      {error && (
        <div className="banner" role="alert">
          {error}
          {ranking && ' The results below are from your previous settings.'}
        </div>
      )}
      {!ranking && !error && <p className="placeholder">Ranking the rooms…</p>}

      {ranking && ranking.rooms.length === 0 && (
        <div className="card empty">
          <h3>No room fits right now</h3>
          <p>{ranking.emptyReason ? EMPTY_REASON[ranking.emptyReason] : 'Try relaxing a need.'}</p>
        </div>
      )}

      {ranking && ranking.rooms.length > 0 && (
        <ol className="ranking">
          {ranking.rooms.map((r) => (
            <RankedRoom
              key={r.room.id}
              score={r}
              profiles={profiles}
              onOpen={() => onOpenRoom(r)}
              asOf={ranking.generatedAt}
              best={r.rank === 1 && ranking.rooms.length > 1}
            />
          ))}
        </ol>
      )}

      {ranking && ranking.excluded.length > 0 && <Excluded rooms={ranking.excluded} />}
    </section>
  )
}

// Measured from when the Pi made the ranking, so it stays consistent with "updated …" above the list.
function FreeSlot({ start, end, asOf }: { start: string; end: string; asOf: string }) {
  const minutesAway = Math.round((new Date(start).getTime() - new Date(asOf).getTime()) / 60_000)
  // The slot is the user's requested length, not how long the room stays free.
  if (minutesAway <= 1) {
    return (
      <p className="free-slot">
        <span className="dot ok" aria-hidden="true" /> Free <strong>now</strong> for your slot:{' '}
        <strong>{formatSlot(start, end)}</strong>
      </p>
    )
  }
  const soon = minutesAway < 120 ? ` (in ${minutesAway} min)` : ''
  return (
    <p className="free-slot">
      <span className="dot mid" aria-hidden="true" /> Next free slot:{' '}
      <strong>{formatSlot(start, end)}</strong>
      {soon}
    </p>
  )
}

function RankedRoom({
  score,
  best,
  asOf,
  profiles,
  onOpen,
}: {
  score: RoomScore
  best: boolean
  asOf: string
  profiles: Profiles
  onOpen: () => void
}) {
  const { room, rank, freeSlot, contributions, missing, stale } = score
  return (
    <li className={best ? 'card ranked best' : 'card ranked'}>
      <header className="ranked-header">
        <span className="rank" aria-label={`Rank ${rank}`}>
          {rank}
        </span>
        <div className="ranked-title">
          <h3>
            <button type="button" className="room-link" onClick={onOpen}>
              {displayRoomName(room.name)}
            </button>
          </h3>
          <div className="tags">
            {best && <span className="tag best-tag">Best match</span>}
            <span className="tag">{room.capacity} seats</span>
            {room.accessible && <span className="tag">Accessible</span>}
          </div>
        </div>
        <div className="score">
          <span className="score-value">{formatPercent(score.score)}</span>
          <span className="score-label">match</span>
        </div>
      </header>

      <span className="score-bar" aria-hidden="true">
        <span style={{ width: `${score.score * 100}%` }} />
      </span>

      {freeSlot.start && freeSlot.end && (
        <FreeSlot start={freeSlot.start} end={freeSlot.end} asOf={asOf} />
      )}

      {/* Current readings at a glance, in words, coloured by how well each fits the user's wish. */}
      <ul className="chips" aria-label="Current readings">
        {contributions.map((c) => {
          const d = wordFor(c, profiles)
          const exact = `${formatReading(c.criterion, c.value)} ${c.unit}`
          return (
            <li
              key={c.criterion}
              className={`chip-reading ${c.stale ? 'stale' : (d?.level ?? '')}`}
              title={`${QUANTITY_LABEL[c.criterion]}: ${exact}`}
            >
              <span className="chip-label">{QUANTITY_LABEL[c.criterion]}</span>{' '}
              <span className="chip-value">
                {c.stale ? 'no recent data' : (d?.word ?? formatReading(c.criterion, c.value))}
                {!c.stale && d && showsNumber(c.criterion) && (
                  <span className="unit">
                    {' '}
                    {formatReading(c.criterion, c.value)} {shortUnit(c.unit)}
                  </span>
                )}
              </span>
            </li>
          )
        })}
      </ul>

      {stale && (
        <p className="card-message warning">
          One sensor in this room has no recent data. That criterion counts as not met, so the score
          may be lower than the room deserves.
        </p>
      )}
      {missing.length > 0 && (
        <p className="card-message">
          No data for {missing.map((m) => QUANTITY_LABEL[m]).join(', ')}; scored on the other
          criteria only.
        </p>
      )}

      <div className="card-actions">
        <button type="button" className="small" onClick={onOpen}>
          Room details
        </button>
      </div>

      <details className="breakdown">
        <summary>Why this score</summary>
        <table>
          <thead>
            <tr>
              <th scope="col">Criterion</th>
              <th scope="col">Now</th>
              <th scope="col">Fits your wish</th>
              <th scope="col" className="num">
                Weight
              </th>
              <th scope="col" className="num">
                Points
              </th>
            </tr>
          </thead>
          <tbody>
            {contributions.map((c) => (
              <ContributionRow key={c.criterion} c={c} profiles={profiles} />
            ))}
          </tbody>
          <tfoot>
            <tr>
              <th scope="row" colSpan={4}>
                Score (sum of points)
              </th>
              <td className="num">
                <strong>{Math.round(score.score * 100)}</strong>
              </td>
            </tr>
          </tfoot>
        </table>
        <p className="hint">Points = how well it fits × its weight. A perfect room scores 100.</p>
      </details>
    </li>
  )
}

function ContributionRow({ c, profiles }: { c: Contribution; profiles: Profiles }) {
  const points = c.compliance * c.weight * 100
  const d = wordFor(c, profiles)
  const level = d?.level ?? (c.compliance >= 0.99 ? 'ok' : c.compliance <= 0.01 ? 'bad' : 'mid')
  return (
    <tr className={c.stale ? 'stale' : undefined}>
      <th scope="row">{QUANTITY_LABEL[c.criterion]}</th>
      <td>
        {c.stale ? (
          <span className="stale-badge">no recent data</span>
        ) : (
          <>
            {d?.word}{' '}
            <span className="unit">
              {formatReading(c.criterion, c.value)} {shortUnit(c.unit)}
            </span>
          </>
        )}
      </td>
      <td>
        <span className="bar" title={formatPercent(c.compliance)}>
          <span className={level} style={{ width: `${c.compliance * 100}%` }} />
        </span>
        <span className="sr-only">{formatPercent(c.compliance)}</span>
      </td>
      <td className="num">{formatPercent(c.weight)}</td>
      <td className="num">+{points < 10 ? points.toFixed(1) : Math.round(points)}</td>
    </tr>
  )
}

function Excluded({ rooms }: { rooms: ExcludedRoom[] }) {
  return (
    <details className="excluded">
      <summary>
        {rooms.length === 1 ? '1 room left out' : `${rooms.length} rooms left out`} · see why
      </summary>
      <ul>
        {rooms.map(({ room, reasons }) => (
          <li key={room.id}>
            <strong>{displayRoomName(room.name)}</strong>:{' '}
            {reasons.map((r) => EXCLUSION_REASON[r]).join('; ')}
          </li>
        ))}
      </ul>
    </details>
  )
}
