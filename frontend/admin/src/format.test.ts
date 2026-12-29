import { describe, expect, it } from 'vitest'
import { formatAge, formatEnd, formatValue, sameDay, startOfDay } from './format'

const at = (iso: string) => new Date(iso)

describe('startOfDay (Luxembourg midnight, NFR14)', () => {
  it('is 23:00 UTC the day before in winter', () => {
    expect(startOfDay(at('2026-12-19T09:00:00Z')).toISOString()).toBe('2026-12-18T23:00:00.000Z')
  })

  it('is 22:00 UTC the day before in summer', () => {
    expect(startOfDay(at('2026-07-01T10:00:00Z')).toISOString()).toBe('2026-06-30T22:00:00.000Z')
  })

  it('uses the Luxembourg day, not the UTC day, just after local midnight', () => {
    // 23:30 UTC on the 18th is 00:30 on the 19th in Luxembourg.
    expect(startOfDay(at('2026-12-18T23:30:00Z')).toISOString()).toBe('2026-12-18T23:00:00.000Z')
  })

  it('keeps the winter offset on the day summer time starts (29 March 2026)', () => {
    expect(startOfDay(at('2026-03-29T12:00:00Z')).toISOString()).toBe('2026-03-28T23:00:00.000Z')
  })

  it('keeps the summer offset on the day summer time ends (25 October 2026)', () => {
    expect(startOfDay(at('2026-10-25T12:00:00Z')).toISOString()).toBe('2026-10-24T22:00:00.000Z')
  })
})

describe('sameDay and formatEnd', () => {
  it('compares Luxembourg days, not UTC days', () => {
    // Same UTC date, but 23:59 on the 18th and 00:00 on the 19th in Luxembourg.
    expect(sameDay('2026-12-18T22:59:00Z', '2026-12-18T23:00:00Z')).toBe(false)
    expect(sameDay('2026-12-18T23:00:00Z', '2026-12-19T22:59:00Z')).toBe(true)
  })

  it('shows only the time when a booking ends on the day it starts', () => {
    expect(formatEnd('2026-12-21T08:00:00Z', '2026-12-21T10:00:00Z')).toBe('11:00')
  })

  it('shows the date when a booking ends on a later day', () => {
    const end = formatEnd('2026-12-21T20:00:00Z', '2026-12-22T08:00:00Z')
    expect(end).toContain('22')
    expect(end).toContain('Dec')
    expect(end).toContain('09:00')
  })
})

describe('formatValue', () => {
  it('rounds bucket means to one decimal', () => {
    expect(formatValue(20.325000000000006)).toBe('20.3')
  })

  it('does not add decimals to whole numbers', () => {
    expect(formatValue(38)).toBe('38')
  })
})

describe('formatAge', () => {
  const reference = at('2026-12-19T10:00:00Z')
  const ago = (seconds: number) => new Date(reference.getTime() - seconds * 1000).toISOString()

  it('counts seconds, then minutes, hours and days', () => {
    expect(formatAge(ago(40), reference)).toBe('40 s ago')
    expect(formatAge(ago(89), reference)).toBe('89 s ago')
    expect(formatAge(ago(120), reference)).toBe('2 min ago')
    expect(formatAge(ago(3 * 3600), reference)).toBe('3 h ago')
    expect(formatAge(ago(3 * 86400), reference)).toBe('3 days ago')
  })

  it('says never when the sensor has not reported', () => {
    expect(formatAge(null, reference)).toBe('never')
  })

  it('does not show negative ages when the Pi clock is ahead', () => {
    expect(formatAge(ago(-5), reference)).toBe('0 s ago')
  })
})
