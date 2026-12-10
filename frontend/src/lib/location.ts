import type { Place } from '../services/api'

/** What the user typed, plus the place they picked from suggestions (if any). */
export interface LocationValue {
  text: string
  place: Place | null
}

export const EMPTY_LOCATION: LocationValue = { text: '', place: null }

/** Send coordinates when a suggestion was picked (skips server-side geocoding), else the raw text. */
export function toRequestLocation(value: LocationValue): string | Place {
  return value.place ?? value.text.trim()
}
