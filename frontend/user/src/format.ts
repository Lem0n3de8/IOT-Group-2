// Times are stored in UTC by the Pi and shown in Luxembourg time (NFR14), whatever the browser's zone.
export const TIME_ZONE = 'Europe/Luxembourg'

const timeFormat = new Intl.DateTimeFormat('en-GB', {
  timeZone: TIME_ZONE,
  hour: '2-digit',
  minute: '2-digit',
})
const dayFormat = new Intl.DateTimeFormat('en-GB', {
  timeZone: TIME_ZONE,
  weekday: 'short',
  day: 'numeric',
  month: 'short',
})

function dayKey(d: Date): string {
  return new Intl.DateTimeFormat('en-CA', { timeZone: TIME_ZONE }).format(d)
}

/** "14:00" (today), or "Sat 2 Jan, 14:00" on another day; both in Luxembourg time. */
export function formatTime(iso: string | Date, now: Date = new Date()): string {
  const d = typeof iso === 'string' ? new Date(iso) : iso
  const time = timeFormat.format(d)
  return dayKey(d) === dayKey(now) ? time : `${dayFormat.format(d)}, ${time}`
}

/** "14:00 – 15:30", with the day once when both ends are on the same day. */
export function formatSlot(start: string, end: string, now: Date = new Date()): string {
  const s = new Date(start)
  const e = new Date(end)
  const endText = dayKey(s) === dayKey(e) ? timeFormat.format(e) : formatTime(e, now)
  return `${formatTime(s, now)} – ${endText}`
}

export function formatPercent(x: number): string {
  return `${Math.round(x * 100)}%`
}

/** Offset of the Luxembourg zone from UTC at a given instant, in milliseconds (handles summer time). */
function zoneOffsetMs(utcMs: number): number {
  const parts = new Intl.DateTimeFormat('en-US', {
    timeZone: TIME_ZONE,
    hourCycle: 'h23',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  }).formatToParts(new Date(utcMs))
  const get = (t: string) => Number(parts.find((p) => p.type === t)?.value)
  const asUtc = Date.UTC(
    get('year'),
    get('month') - 1,
    get('day'),
    get('hour'),
    get('minute'),
    get('second'),
  )
  return asUtc - Math.floor(utcMs / 1000) * 1000
}

/**
 * Read a date picker value ("2027-01-03T16:00") as Luxembourg time, whatever the browser's zone (NFR14).
 * A value that already names its zone ("…Z", "+01:00") is read as written. Returns an invalid Date on bad input.
 */
export function luxembourgToDate(value: string): Date {
  if (/(Z|[+-]\d\d:?\d\d)$/.test(value)) return new Date(value)
  const m = /^(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d)(?::(\d\d))?$/.exec(value)
  if (!m) return new Date(NaN)
  const [, y, mo, d, h, mi, s] = m.map(Number)
  const wall = Date.UTC(y, mo - 1, d, h, mi, s || 0)
  // First guess with the offset at that wall time, then correct once around a summer-time change.
  let utc = wall - zoneOffsetMs(wall)
  const second = wall - zoneOffsetMs(utc)
  if (second !== utc) utc = second
  return new Date(utc)
}
