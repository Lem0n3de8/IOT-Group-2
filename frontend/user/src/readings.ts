// How a sensor value is shown to people: a plain word with a colour level, and the number where people know the
// unit (°C, %). The sensors' own scales (light 0–1023, air index 0–1023, loudness %) stay in the tooltip.
import type { Profile, Quantity } from './api/client'

export type Level = 'ok' | 'mid' | 'bad'

/** 1 inside the ideal range [b, c], 0 outside [a, d], linear in between; an empty side has no limit. */
export function fit(value: number, p: Profile): number {
  const { a, b, c, d } = p
  if (b !== null && b !== undefined && value < b) {
    if (a === null || a === undefined || a >= b) return value < b ? 0 : 1
    return value <= a ? 0 : (value - a) / (b - a)
  }
  if (c !== null && c !== undefined && value > c) {
    if (d === null || d === undefined || d <= c) return 0
    return value >= d ? 0 : (d - value) / (d - c)
  }
  return 1
}

export function levelOf(compliance: number): Level {
  if (compliance >= 0.99) return 'ok'
  if (compliance <= 0.01) return 'bad'
  return 'mid'
}

// Words for each side of the profile: [too low: bad, a bit low: mid, ideal, a bit high: mid, too high: bad].
const WORDS: Partial<Record<Quantity, [string, string, string, string, string]>> = {
  temperature: ['Cold', 'Cool', 'Comfortable', 'Warm', 'Hot'],
  humidity: ['Very dry', 'Dry', 'Comfortable', 'Humid', 'Very humid'],
  sound: ['Quiet', 'Quiet', 'Quiet', 'Some noise', 'Noisy'],
  light: ['Dark', 'Dim', 'Good light', 'Bright', 'Too bright'],
  airQuality: ['Fresh', 'Fresh', 'Fresh', 'Fair', 'Stuffy'],
}

// CO₂ is not a ranking criterion; common indoor guidance: below 800 ppm fresh, above 1200 ppm stuffy.
const CO2_PROFILE: Profile = { a: null, b: null, c: 800, d: 1200 }

export interface Description {
  word: string
  level: Level
}

/**
 * Plain-language reading. `profile` is the user's (or default) desired profile; `compliance` can be passed when
 * the Pi already computed it (ranking), otherwise it is derived from the profile.
 */
export function describe(
  quantity: Quantity,
  value: number,
  profile?: Profile,
  compliance?: number,
): Description | null {
  const p = quantity === 'co2' ? CO2_PROFILE : profile
  if (!p) return null
  const level = levelOf(compliance ?? fit(value, p))
  const words = quantity === 'co2' ? WORDS.airQuality : WORDS[quantity]
  if (!words) return null
  if (level === 'ok') return { word: words[2], level }
  const low = p.b !== null && p.b !== undefined && value < p.b
  const index = low ? (level === 'bad' ? 0 : 1) : level === 'bad' ? 4 : 3
  return { word: words[index], level }
}

const DECIMALS: Partial<Record<Quantity, number>> = { temperature: 1 }

/** Whole numbers except temperature (one decimal). */
export function formatReading(quantity: Quantity, value: number): string {
  return value.toFixed(DECIMALS[quantity] ?? 0)
}

/** People know °C, % and ppm; the other scales are the sensors' own and only go in tooltips. */
export function showsNumber(quantity: Quantity): boolean {
  return quantity === 'temperature' || quantity === 'humidity' || quantity === 'co2'
}

/** Short unit for display next to a number: "°C", "%", "ppm". */
export function shortUnit(unit: string): string {
  return unit.split(' ')[0]
}

/** Unit as written in the desired-conditions editor, where people type numbers on the sensors' scale. */
export const EDITOR_UNIT: Partial<Record<Quantity, string>> = {
  temperature: '°C',
  humidity: '%',
  sound: 'loudness 0–100, lower is quieter',
  light: 'light level 0–1023',
  airQuality: 'air index 0–1023, lower is fresher',
}
