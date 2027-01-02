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
