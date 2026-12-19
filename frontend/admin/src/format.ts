import type { Quantity } from './api/client'

// The API speaks UTC; people read Luxembourg time (NFR14).
export const TIME_ZONE = 'Europe/Luxembourg'

const timeFormat = new Intl.DateTimeFormat('en-GB', {
  timeZone: TIME_ZONE,
  hour: '2-digit',
  minute: '2-digit',
})
const dateTimeFormat = new Intl.DateTimeFormat('en-GB', {
  timeZone: TIME_ZONE,
  day: '2-digit',
  month: 'short',
  hour: '2-digit',
  minute: '2-digit',
})

export const formatTime = (date: Date | string | number) => timeFormat.format(new Date(date))
export const formatDateTime = (date: Date | string | number) =>
  dateTimeFormat.format(new Date(date))

// Calendar date and clock time in Luxembourg as numbers, for date arithmetic.
const partsFormat = new Intl.DateTimeFormat('en-GB', {
  timeZone: TIME_ZONE,
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  second: '2-digit',
  hourCycle: 'h23',
})

function zoneParts(instant: number) {
  const parts = Object.fromEntries(
    partsFormat.formatToParts(new Date(instant)).map((part) => [part.type, Number(part.value)]),
  )
  return parts as Record<'year' | 'month' | 'day' | 'hour' | 'minute' | 'second', number>
}

/** Midnight in Luxembourg of the day that contains `date`: not the browser's midnight (NFR14). */
export function startOfDay(date: Date): Date {
  const { year, month, day } = zoneParts(date.getTime())
  const midnightAsUtc = Date.UTC(year, month - 1, day)
  // Luxembourg's offset from UTC at that moment: 1 h in winter, 2 h in summer. Daylight saving
  // changes at 02:00 or 03:00 local time, never across midnight, so this offset is midnight's.
  const p = zoneParts(midnightAsUtc)
  const offset = Date.UTC(p.year, p.month - 1, p.day, p.hour, p.minute, p.second) - midnightAsUtc
  return new Date(midnightAsUtc - offset)
}

/** True when both instants fall on the same calendar day in Luxembourg. */
export function sameDay(a: Date | string, b: Date | string): boolean {
  const x = zoneParts(new Date(a).getTime())
  const y = zoneParts(new Date(b).getTime())
  return x.year === y.year && x.month === y.month && x.day === y.day
}

/** The end of a period: the time alone when it ends on the day it starts, else date and time. */
export const formatEnd = (start: Date | string, end: Date | string) =>
  sameDay(start, end) ? formatTime(end) : formatDateTime(end)

// Bucketed values are means (20.325000000000006): one decimal is all the sensors can resolve.
const valueFormat = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 1 })
export const formatValue = (value: number) => valueFormat.format(value)

/** "40 s ago", "12 min ago"… measured against `reference` (the time the data was loaded). */
export function formatAge(iso: string | null | undefined, reference: Date): string {
  if (!iso) return 'never'
  const seconds = Math.max(0, Math.round((reference.getTime() - new Date(iso).getTime()) / 1000))
  if (seconds < 90) return `${seconds} s ago`
  if (seconds < 90 * 60) return `${Math.round(seconds / 60)} min ago`
  if (seconds < 36 * 3600) return `${Math.round(seconds / 3600)} h ago`
  return `${Math.round(seconds / 86400)} days ago`
}

// Display order and names. The units come from the API, as the hardware delivers them (D18).
export const QUANTITIES: { id: Quantity; label: string }[] = [
  { id: 'temperature', label: 'Temperature' },
  { id: 'humidity', label: 'Humidity' },
  { id: 'sound', label: 'Sound' },
  { id: 'light', label: 'Light' },
  { id: 'airQuality', label: 'Air quality' },
  { id: 'co2', label: 'CO₂' },
  { id: 'pressure', label: 'Pressure' },
]

export const quantityLabel = (id: Quantity) => QUANTITIES.find((q) => q.id === id)?.label ?? id
export const quantityRank = (id: Quantity) => {
  const index = QUANTITIES.findIndex((q) => q.id === id)
  return index === -1 ? QUANTITIES.length : index
}
