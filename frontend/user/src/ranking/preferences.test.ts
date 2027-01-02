import { describe, expect, it } from 'vitest'
import type { Criterion } from '../api/client'
import {
  applyPreset,
  criterionPairs,
  DEFAULT_PREFERENCES,
  describeSlider,
  isProfileOrdered,
  PRESETS,
  customWindowProblem,
  joinLocal,
  splitLocal,
  ratioToSlider,
  setRating,
  sliderToSaaty,
  toRankingQuery,
} from './preferences'

const criterion = (
  name: Criterion['name'],
  a: number | null,
  b: number | null,
  c: number | null,
  d: number | null,
): Criterion => ({
  name,
  unit: '',
  profile: { a, b, c, d },
  source: '',
  basis: 'regulation',
})

const CRITERIA: Criterion[] = [
  criterion('temperature', 19, 20, 24, 25),
  criterion('humidity', 20, 25, 60, 70),
  criterion('sound', null, null, 15, 40),
  criterion('light', 100, 250, 900, 1000),
  criterion('airQuality', null, null, 250, 450),
]
const NAMES = CRITERIA.map((c) => c.name)
const NOW = new Date('2027-01-02T10:00:00Z')

describe('toRankingQuery', () => {
  it('sends nothing when the user changed nothing, so the API defaults apply', () => {
    expect(toRankingQuery(DEFAULT_PREFERENCES, CRITERIA, NOW).toString()).toBe('')
  })

  it('sends needs, a relative window and the slot length', () => {
    const q = toRankingQuery(
      {
        ...DEFAULT_PREFERENCES,
        facilities: ['videoprojector', 'computers'],
        minSeats: 20,
        accessible: true,
        window: '3h',
        slotMinutes: 90,
      },
      CRITERIA,
      NOW,
    )
    expect(q.getAll('facility')).toEqual(['videoprojector', 'computers'])
    expect(q.get('minSeats')).toBe('20')
    expect(q.get('accessible')).toBe('true')
    expect(q.get('to')).toBe('2027-01-02T13:00:00.000Z')
    expect(q.has('from')).toBe(false)
    expect(q.get('slotMinutes')).toBe('90')
  })

  it('sends every pair once one comparison is set', () => {
    const q = toRankingQuery(
      { ...DEFAULT_PREFERENCES, comparisons: { 'temperature:airQuality': 4, 'sound:light': -2 } },
      CRITERIA,
      NOW,
    )
    const compare = q.getAll('compare')
    expect(compare).toHaveLength(10)
    expect(compare).toContain('temperature:airQuality:5')
    expect(compare).toContain('sound:light:1/3')
    expect(compare).toContain('temperature:humidity:1')
  })

  it('sends only changed profiles, with empty values for open sides', () => {
    const q = toRankingQuery(
      {
        ...DEFAULT_PREFERENCES,
        profiles: {
          temperature: { a: 17, b: 18, c: 20, d: 22 },
          humidity: { a: 20, b: 25, c: 60, d: 70 }, // same as the default
          sound: { a: null, b: null, c: 10, d: 30 },
        },
      },
      CRITERIA,
      NOW,
    )
    expect(q.getAll('profile')).toEqual(['temperature:17,18,20,22', 'sound:,,10,30'])
  })

  it('does not send a profile that is not ordered (the API would refuse the whole request)', () => {
    const q = toRankingQuery(
      { ...DEFAULT_PREFERENCES, profiles: { temperature: { a: 22, b: 18, c: 20, d: 24 } } },
      CRITERIA,
      NOW,
    )
    expect(q.has('profile')).toBe(false)
  })
})

describe('Saaty slider', () => {
  it('maps positions to Saaty values in both directions', () => {
    expect(sliderToSaaty(0)).toBe('1')
    expect(sliderToSaaty(2)).toBe('3')
    expect(sliderToSaaty(8)).toBe('9')
    expect(sliderToSaaty(-4)).toBe('1/5')
    expect(sliderToSaaty(12)).toBe('9') // clamped
  })

  it('rounds a ratio to the nearest position', () => {
    expect(ratioToSlider(1)).toBe(0)
    expect(ratioToSlider(3)).toBe(2)
    expect(ratioToSlider(1.5)).toBe(1)
    expect(ratioToSlider(1 / 4)).toBe(-3)
  })

  it('describes a position in words', () => {
    expect(describeSlider(0, 'Noise', 'Light')).toBe('Noise and Light matter equally')
    expect(describeSlider(4, 'Noise', 'Light')).toBe('Noise matters more than Light: strongly (5×)')
    expect(describeSlider(-2, 'Noise', 'Light')).toBe(
      'Light matters more than Noise: moderately (3×)',
    )
  })
})

describe('presets and helpers', () => {
  it('lists 10 pairs for 5 criteria', () => {
    expect(criterionPairs(NAMES)).toHaveLength(10)
  })

  it('applies a preset: needs and comparisons replaced, window kept', () => {
    const lecture = PRESETS.find((p) => p.id === 'lecture')!
    const prefs = applyPreset({ ...DEFAULT_PREFERENCES, window: '7d' }, lecture, NAMES)
    expect(prefs.facilities).toEqual(['videoprojector'])
    expect(prefs.minSeats).toBe(20)
    expect(prefs.window).toBe('7d')
    expect(prefs.comparisons['temperature:sound']).toBe(2) // 3 : 1 -> "3"
    expect(prefs.comparisons['temperature:airQuality']).toBeUndefined() // 3 : 3 -> equal
    expect(prefs.ratings).toEqual({
      temperature: 3,
      airQuality: 3,
      light: 2,
      humidity: 1,
      sound: 1,
    })
  })

  it('turns simple ratings into comparisons; unrated criteria count as normal (3)', () => {
    let prefs = setRating(DEFAULT_PREFERENCES, 'sound', 5, NAMES)
    prefs = setRating(prefs, 'light', 1, NAMES)
    expect(prefs.comparisons['sound:light']).toBe(4) // 5 : 1 -> "5"
    expect(prefs.comparisons['temperature:sound']).toBe(-1) // 3 : 5 -> 1/2 (rounded)
    expect(prefs.comparisons['temperature:light']).toBe(2) // 3 : 1 -> "3"
    expect(prefs.comparisons['temperature:humidity']).toBeUndefined() // 3 : 3 -> equal
    const q = toRankingQuery(prefs, CRITERIA, NOW)
    expect(q.getAll('compare')).toHaveLength(10)
  })

  it('rating everything the same is the same as all equal', () => {
    const prefs = NAMES.reduce((p, n) => setRating(p, n, 4, NAMES), DEFAULT_PREFERENCES)
    expect(toRankingQuery(prefs, CRITERIA, NOW).has('compare')).toBe(false)
  })

  it('checks that a profile goes up, ignoring open sides', () => {
    expect(isProfileOrdered({ a: 19, b: 20, c: 24, d: 25 })).toBe(true)
    expect(isProfileOrdered({ a: null, b: null, c: 15, d: 40 })).toBe(true)
    expect(isProfileOrdered({ a: 21, b: 20, c: 24, d: 25 })).toBe(false)
  })
})

describe('custom time window', () => {
  // NOW is 2027-01-02T10:00Z; datetime-local values are read in the test machine's time zone, so use full ISO here.
  const custom = (customFrom: string, customTo: string) => ({
    ...DEFAULT_PREFERENCES,
    window: 'custom' as const,
    customFrom,
    customTo,
  })

  it('accepts a normal window and sends it', () => {
    const prefs = custom('2027-01-02T12:00:00Z', '2027-01-02T16:00:00Z')
    expect(customWindowProblem(prefs, NOW)).toBeNull()
    const q = toRankingQuery(prefs, CRITERIA, NOW)
    expect(q.get('from')).toBe('2027-01-02T12:00:00.000Z')
    expect(q.get('to')).toBe('2027-01-02T16:00:00.000Z')
  })

  it('explains each refused case and falls back to the default window', () => {
    const cases: [string, string, string][] = [
      ['2027-01-02T16:00:00Z', '2027-01-02T12:00:00Z', 'The end must be after the start.'],
      ['2027-01-01T08:00:00Z', '2027-01-01T09:00:00Z', 'This time window is already over.'],
      ['2027-01-02T12:00:00Z', '2027-01-20T12:00:00Z', 'The end can be at most 14 days from now.'],
      [
        '2027-01-02T12:00:00Z',
        '2027-01-02T12:30:00Z',
        'The window is shorter than the slot you need.',
      ],
    ]
    for (const [from, to, message] of cases) {
      const prefs = custom(from, to)
      expect(customWindowProblem(prefs, NOW)).toBe(message)
      const q = toRankingQuery(prefs, CRITERIA, NOW)
      expect(q.has('from') || q.has('to')).toBe(false)
    }
  })
})

describe('date and time inputs', () => {
  it('fills in the default time when only a date is picked', () => {
    expect(joinLocal('2027-01-21', '', '09:00')).toBe('2027-01-21T09:00')
    expect(joinLocal('2027-01-21', '14:30', '09:00')).toBe('2027-01-21T14:30')
    expect(joinLocal('', '14:30', '09:00')).toBe('')
  })

  it('splits a stored value back into date and time', () => {
    expect(splitLocal('2027-01-21T14:30')).toEqual({ date: '2027-01-21', time: '14:30' })
    expect(splitLocal('')).toEqual({ date: '', time: '' })
  })

  it('flags a date range like the one in the bug report (To before From, times left empty)', () => {
    const prefs = {
      ...DEFAULT_PREFERENCES,
      window: 'custom' as const,
      customFrom: joinLocal('2027-01-21', '', '09:00'),
      customTo: joinLocal('2027-01-06', '', '18:00'),
    }
    expect(customWindowProblem(prefs, NOW)).toBe('The end must be after the start.')
  })
})
