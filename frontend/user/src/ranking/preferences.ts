// The user's needs and preferences, and how they become REST API 2 query parameters (pi/openapi.yaml).
// Pure functions only, so they are unit tested (preferences.test.ts).
import type { Criterion, Profile, Quantity } from '../api/client'
import { luxembourgToDate } from '../format'

/** Saaty slider position for one pair: 0 = equal, +n = A is (n+1) times as important, -n = B is. */
export type SliderValue = number // integer in [-8, 8]

/** 1 not important, 2 a little, 3 normal, 4 very, 5 essential. */
export type Rating = 1 | 2 | 3 | 4 | 5

export const DEFAULT_RATING: Rating = 3

export type WindowChoice = '3h' | '12h' | '48h' | '7d' | '14d' | 'custom'

export interface Preferences {
  facilities: string[]
  minSeats: number | null
  accessible: boolean
  window: WindowChoice
  /** Only used with window 'custom'; values of <input type="datetime-local">, read as Luxembourg time. */
  customFrom: string
  customTo: string
  slotMinutes: number
  /** Key is pairKey(a, b) with a before b in the criteria order. Missing means equal. */
  comparisons: Record<string, SliderValue>
  /**
   * Simple importance rating per criterion (1 to 5, 3 = normal), from which the comparisons are derived.
   * null once the user edits a pair directly (Advanced), so the ratings no longer describe the comparisons.
   */
  ratings: Partial<Record<Quantity, Rating>> | null
  /** Only the criteria whose profile the user changed. */
  profiles: Partial<Record<Quantity, Profile>>
}

export const DEFAULT_PREFERENCES: Preferences = {
  facilities: [],
  minSeats: null,
  accessible: false,
  window: '48h',
  customFrom: '',
  customTo: '',
  slotMinutes: 60,
  comparisons: {},
  ratings: {},
  profiles: {},
}

export const WINDOW_HOURS: Record<Exclude<WindowChoice, 'custom'>, number> = {
  '3h': 3,
  '12h': 12,
  '48h': 48,
  '7d': 24 * 7,
  '14d': 24 * 14 - 1, // the API refuses a window ending more than 14 days ahead; keep a margin
}

export const SLOT_CHOICES = [30, 60, 90, 120, 180, 240]

export function pairKey(a: Quantity, b: Quantity): string {
  return `${a}:${b}`
}

/** Every unordered pair of criteria, in criteria order: 10 pairs for 5 criteria. */
export function criterionPairs(names: Quantity[]): [Quantity, Quantity][] {
  const pairs: [Quantity, Quantity][] = []
  names.forEach((a, i) => names.slice(i + 1).forEach((b) => pairs.push([a, b])))
  return pairs
}

/** Slider position to the Saaty value of "A compared with B", written as the API expects ("3" or "1/5"). */
export function sliderToSaaty(value: SliderValue): string {
  const v = Math.max(-8, Math.min(8, Math.round(value)))
  if (v === 0) return '1'
  return v > 0 ? String(v + 1) : `1/${1 - v}`
}

/** Saaty ratio (A over B, any positive number) to the nearest slider position. */
export function ratioToSlider(ratio: number): SliderValue {
  if (ratio >= 1) return Math.min(8, Math.round(ratio) - 1)
  return -Math.min(8, Math.round(1 / ratio) - 1)
}

// Saaty's scale: 3 moderate, 5 strong, 7 very strong, 9 extreme; even numbers lie in between.
const SAATY_WORDS = [
  '',
  'slightly',
  'moderately',
  'moderately to strongly',
  'strongly',
  'strongly to very strongly',
  'very strongly',
  'very strongly to extremely',
  'extremely',
]

/** Plain-language reading of a slider position, for the label under it. */
export function describeSlider(value: SliderValue, labelA: string, labelB: string): string {
  if (value === 0) return `${labelA} and ${labelB} matter equally`
  const factor = Math.abs(value) + 1
  const [more, less] = value > 0 ? [labelA, labelB] : [labelB, labelA]
  return `${more} matters more than ${less}: ${SAATY_WORDS[factor - 1]} (${factor}×)`
}

function profileText(p: Profile): string {
  const part = (x: number | null | undefined) => (x === null || x === undefined ? '' : String(x))
  return [p.a, p.b, p.c, p.d].map(part).join(',')
}

/** True when the profile is ordered a <= b <= c <= d over the values that are set (the API's rule). */
export function isProfileOrdered(p: Profile): boolean {
  const set = [p.a, p.b, p.c, p.d].filter((x): x is number => x !== null && x !== undefined)
  return set.every((x, i) => i === 0 || set[i - 1] <= x)
}

export function sameProfile(p: Profile, q: Profile): boolean {
  return p.a === q.a && p.b === q.b && p.c === q.c && p.d === q.d
}

/** Start and end of the time window as ISO strings, or null for the API's own defaults. */
/** Split a stored custom value ("2027-01-03T16:00") into its date and time parts for the two inputs. */
export function splitLocal(value: string): { date: string; time: string } {
  const [date = '', time = ''] = value.split('T')
  return { date, time: time.slice(0, 5) }
}

/**
 * Join a date and a time into the stored value. A missing time takes `defaultTime`, so picking only a date already
 * gives a usable window; no date means "not set".
 */
export function joinLocal(date: string, time: string, defaultTime: string): string {
  if (!date) return ''
  return `${date}T${time || defaultTime}`
}

export const DEFAULT_FROM_TIME = '09:00'
export const DEFAULT_TO_TIME = '18:00'

const MAX_AHEAD_MS = 14 * 24 * 3_600_000

/**
 * What is wrong with a custom window, in words for the form, or null when it is fine (or not custom).
 * The Pi refuses these cases; catching them here gives a clear message and keeps the ranking on the defaults.
 */
export function customWindowProblem(prefs: Preferences, now: Date): string | null {
  if (prefs.window !== 'custom') return null
  const from = prefs.customFrom ? luxembourgToDate(prefs.customFrom) : now
  const to = prefs.customTo ? luxembourgToDate(prefs.customTo) : null
  if (isNaN(from.getTime()) || (to && isNaN(to.getTime()))) return 'One of the dates is not valid.'
  if (!to) return null
  if (to <= from) return 'The end must be after the start.'
  if (to <= now) return 'This time window is already over.'
  if (to.getTime() - now.getTime() > MAX_AHEAD_MS) return 'The end can be at most 14 days from now.'
  if (to.getTime() - Math.max(from.getTime(), now.getTime()) < prefs.slotMinutes * 60_000)
    return 'The window is shorter than the slot you need.'
  return null
}

export function timeWindow(prefs: Preferences, now: Date): { from?: string; to?: string } {
  if (prefs.window === 'custom') {
    if (customWindowProblem(prefs, now)) return {} // fall back to the API's default window
    const from = prefs.customFrom ? luxembourgToDate(prefs.customFrom) : null
    const to = prefs.customTo ? luxembourgToDate(prefs.customTo) : null
    return {
      from: from && !isNaN(from.getTime()) ? from.toISOString() : undefined,
      to: to && !isNaN(to.getTime()) ? to.toISOString() : undefined,
    }
  }
  if (prefs.window === '48h') return {} // the API's default window
  const to = new Date(now.getTime() + WINDOW_HOURS[prefs.window] * 3_600_000)
  return { to: to.toISOString() }
}

/**
 * Build the REST API 2 query. Defaults are left out, so a user who changes nothing sends no parameters at all.
 * Once any comparison is set, every pair is sent (the API counts a missing pair as 1 anyway).
 */
export function toRankingQuery(
  prefs: Preferences,
  criteria: Criterion[],
  now: Date = new Date(),
): URLSearchParams {
  const q = new URLSearchParams()
  prefs.facilities.forEach((f) => q.append('facility', f))
  if (prefs.minSeats && prefs.minSeats > 0) q.set('minSeats', String(Math.round(prefs.minSeats)))
  if (prefs.accessible) q.set('accessible', 'true')

  const { from, to } = timeWindow(prefs, now)
  if (from) q.set('from', from)
  if (to) q.set('to', to)
  if (prefs.slotMinutes !== 60) q.set('slotMinutes', String(prefs.slotMinutes))

  const names = criteria.map((c) => c.name)
  const pairs = criterionPairs(names)
  if (pairs.some(([a, b]) => (prefs.comparisons[pairKey(a, b)] ?? 0) !== 0)) {
    pairs.forEach(([a, b]) => {
      q.append('compare', `${a}:${b}:${sliderToSaaty(prefs.comparisons[pairKey(a, b)] ?? 0)}`)
    })
  }

  criteria.forEach((c) => {
    const p = prefs.profiles[c.name]
    // An unordered profile is shown as an error in the form and not sent (the API would refuse it).
    if (p && isProfileOrdered(p) && !sameProfile(p, c.profile))
      q.append('profile', `${c.name}:${profileText(p)}`)
  })
  return q
}

// Presets fill in needs and importance. Placeholders in the page until Daniel's presets arrive (#47, #105);
// importance is given as relative priorities and turned into comparisons, so the matrix stays consistent.
export interface Preset {
  id: string
  label: string
  description: string
  priorities: Partial<Record<Quantity, number>>
  needs: Partial<Pick<Preferences, 'facilities' | 'minSeats' | 'slotMinutes'>>
}

export const PRESETS: Preset[] = [
  {
    id: 'balanced',
    label: 'Balanced',
    description: 'Every criterion counts the same',
    priorities: {},
    needs: {},
  },
  {
    id: 'lecture',
    label: 'Lecture',
    description: 'Projector, 20+ seats, 90 min; fresh air and temperature first',
    priorities: { temperature: 3, airQuality: 3, light: 2, humidity: 1, sound: 1 },
    needs: { facilities: ['videoprojector'], minSeats: 20, slotMinutes: 90 },
  },
  {
    id: 'quiet-study',
    label: 'Quiet study',
    description: '2 h; quiet first, then fresh air',
    priorities: { sound: 4, airQuality: 3, temperature: 2, light: 2, humidity: 1 },
    needs: { slotMinutes: 120 },
  },
]

/**
 * Pairwise comparisons from one priority per criterion: A over B is priority(A) / priority(B), rounded to the
 * Saaty scale. Comparisons made this way are (almost) perfectly consistent.
 */
export function comparisonsFromPriorities(
  priorities: Partial<Record<Quantity, number>>,
  names: Quantity[],
  fallback = 1,
): Record<string, SliderValue> {
  const comparisons: Record<string, SliderValue> = {}
  criterionPairs(names).forEach(([a, b]) => {
    const v = ratioToSlider((priorities[a] ?? fallback) / (priorities[b] ?? fallback))
    if (v !== 0) comparisons[pairKey(a, b)] = v
  })
  return comparisons
}

/** Set one simple rating; the comparisons follow from all the ratings. */
export function setRating(
  prefs: Preferences,
  name: Quantity,
  rating: Rating,
  names: Quantity[],
): Preferences {
  const ratings = { ...(prefs.ratings ?? {}), [name]: rating }
  return {
    ...prefs,
    ratings,
    comparisons: comparisonsFromPriorities(ratings, names, DEFAULT_RATING),
  }
}

/** Apply a preset: its needs and importance replace the current ones; profiles and the time window stay. */
export function applyPreset(prefs: Preferences, preset: Preset, names: Quantity[]): Preferences {
  const ratings: Partial<Record<Quantity, Rating>> = {}
  names.forEach((n) => {
    const p = preset.priorities[n]
    if (p !== undefined) ratings[n] = Math.max(1, Math.min(5, Math.round(p))) as Rating
  })
  return {
    ...prefs,
    facilities: preset.needs.facilities ?? [],
    minSeats: preset.needs.minSeats ?? null,
    slotMinutes: preset.needs.slotMinutes ?? 60,
    comparisons: comparisonsFromPriorities(preset.priorities, names),
    ratings: Object.keys(ratings).length ? ratings : {},
  }
}
