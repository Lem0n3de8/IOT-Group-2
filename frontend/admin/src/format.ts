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
