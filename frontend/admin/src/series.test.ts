import { describe, expect, it } from 'vitest'
import type { ReadingSeries } from './api/client'
import { withBreaks } from './series'

const series = (...minutes: number[]): ReadingSeries => ({
  roomId: 'Room_1',
  quantity: 'temperature',
  unit: '°C',
  readings: minutes.map((m) => ({
    timestamp: new Date(Date.UTC(2026, 11, 19, 9, m)).toISOString(),
    value: 20 + m / 100,
  })),
})

const minute = (m: number) => Date.UTC(2026, 11, 19, 9, m)

describe('withBreaks', () => {
  it('keeps a continuous series as it is', () => {
    expect(withBreaks(series(0, 5, 10), 5)).toEqual([
      [minute(0), 20],
      [minute(5), 20.05],
      [minute(10), 20.1],
    ])
  })

  it('inserts a null where more than 2.5 buckets are missing, so the line breaks', () => {
    const points = withBreaks(series(0, 5, 30), 5)
    expect(points).toHaveLength(4)
    expect(points[2]).toEqual([(minute(5) + minute(30)) / 2, null])
    expect(points[3]).toEqual([minute(30), 20.3])
  })

  it('tolerates one or two missing buckets', () => {
    expect(withBreaks(series(0, 12), 5).some(([, value]) => value === null)).toBe(false)
  })

  it('handles empty and single-reading series', () => {
    expect(withBreaks(series(), 5)).toEqual([])
    expect(withBreaks(series(7), 5)).toEqual([[minute(7), 20.07]])
  })
})
