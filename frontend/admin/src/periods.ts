// Bucket sizes keep every plot at a few hundred points at most. The API requires buckets above 24 h.
export const PERIODS = [
  { id: '1h', label: 'Last hour', hours: 1, bucketMinutes: 1 },
  { id: '6h', label: '6 hours', hours: 6, bucketMinutes: 2 },
  { id: '24h', label: '24 hours', hours: 24, bucketMinutes: 10 },
  { id: '7d', label: '7 days', hours: 7 * 24, bucketMinutes: 60 },
  { id: '30d', label: '30 days', hours: 30 * 24, bucketMinutes: 240 },
] as const

export type PeriodId = (typeof PERIODS)[number]['id']
