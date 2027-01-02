// Words shown to users for the API's codes. `Record` makes TypeScript complain when the contract adds a code.
import type { ExcludedRoom, Quantity, Ranking } from './api/client'

export const QUANTITY_LABEL: Record<Quantity, string> = {
  temperature: 'Temperature',
  humidity: 'Humidity',
  co2: 'CO₂',
  airQuality: 'Air quality',
  sound: 'Noise',
  light: 'Light',
  pressure: 'Pressure',
}

const FACILITY_LABEL: Record<string, string> = {
  videoprojector: 'Projector',
  computers: 'Computers',
  robots_for_training: 'Training robots',
}

/** Facility types come from the facilities service; unknown ones get a readable version of their code. */
export function facilityLabel(type: string): string {
  if (FACILITY_LABEL[type]) return FACILITY_LABEL[type]
  const words = type.replace(/[_-]+/g, ' ').trim()
  return words.charAt(0).toUpperCase() + words.slice(1)
}

type Reason = ExcludedRoom['reasons'][number]

export const EXCLUSION_REASON: Record<Reason, string> = {
  alert: 'a danger is reported in the room',
  facility: 'a required facility is missing',
  seats: 'not enough seats',
  accessible: 'not marked accessible',
  calendar: 'no free slot in your time window',
}

type EmptyReason = NonNullable<Ranking['emptyReason']>

export const EMPTY_REASON: Record<EmptyReason, string> = {
  alert: 'Every room that fits has a danger warning right now.',
  facility: 'No room has all the facilities you asked for. Try unticking one.',
  seats: 'No room has that many seats. Try a smaller number.',
  accessible: 'No room that fits is marked accessible.',
  calendar:
    'No room is free for that long in your time window. Try a shorter slot or a longer window.',
  no_rooms: 'No rooms are set up yet.',
  calendar_unknown:
    'The room bookings could not be read yet, so no room can be called free. Try again in a minute.',
}

/** Room names as people write them: the demo data uses ids such as "Room_1". */
export function displayRoomName(name: string): string {
  return name.replace(/_/g, ' ').trim()
}
