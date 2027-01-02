import { describe as group, expect, it } from 'vitest'
import { luxembourgToDate } from './format'
import { describe, fit, formatReading } from './readings'

const TEMP = { a: 19, b: 20, c: 24, d: 25 }
const SOUND = { a: null, b: null, c: 15, d: 40 }

group('fit', () => {
  it('is 1 in the ideal range, 0 beyond the limits, linear in between', () => {
    expect(fit(22, TEMP)).toBe(1)
    expect(fit(18, TEMP)).toBe(0)
    expect(fit(19.5, TEMP)).toBeCloseTo(0.5)
    expect(fit(24.5, TEMP)).toBeCloseTo(0.5)
    expect(fit(26, TEMP)).toBe(0)
  })

  it('treats an empty side as no limit', () => {
    expect(fit(0, SOUND)).toBe(1)
    expect(fit(27.5, SOUND)).toBeCloseTo(0.5)
    expect(fit(50, SOUND)).toBe(0)
  })
})

group('describe', () => {
  it('gives a word and a level for each side of the profile', () => {
    expect(describe('temperature', 22, TEMP)).toEqual({ word: 'Comfortable', level: 'ok' })
    expect(describe('temperature', 19.5, TEMP)).toEqual({ word: 'Cool', level: 'mid' })
    expect(describe('temperature', 17, TEMP)).toEqual({ word: 'Cold', level: 'bad' })
    expect(describe('temperature', 24.5, TEMP)).toEqual({ word: 'Warm', level: 'mid' })
    expect(describe('sound', 46, SOUND)).toEqual({ word: 'Noisy', level: 'bad' })
  })

  it('uses the compliance computed by the Pi when given', () => {
    expect(describe('sound', 20, SOUND, 1)).toEqual({ word: 'Quiet', level: 'ok' })
  })

  it('describes CO₂ with common indoor guidance, without a profile', () => {
    expect(describe('co2', 600)).toEqual({ word: 'Fresh', level: 'ok' })
    expect(describe('co2', 1000)?.level).toBe('mid')
    expect(describe('co2', 1500)).toEqual({ word: 'Stuffy', level: 'bad' })
  })
})

group('formatReading and Luxembourg dates', () => {
  it('shows whole numbers except temperature', () => {
    expect(formatReading('airQuality', 215.1)).toBe('215')
    expect(formatReading('temperature', 21.26)).toBe('21.3')
  })

  it('reads picker values as Luxembourg time, in winter and summer', () => {
    expect(luxembourgToDate('2027-01-03T16:00').toISOString()).toBe('2027-01-03T15:00:00.000Z')
    expect(luxembourgToDate('2027-07-03T16:00').toISOString()).toBe('2027-07-03T14:00:00.000Z')
    expect(luxembourgToDate('2027-01-03T16:00:00Z').toISOString()).toBe('2027-01-03T16:00:00.000Z')
    expect(isNaN(luxembourgToDate('not a date').getTime())).toBe(true)
  })
})
