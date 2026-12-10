import { format } from 'date-fns'

export const HOUR_MS = 3_600_000

export function formatMiles(miles: number): string {
  if (miles > 0 && miles < 10) return `${miles.toFixed(1)} mi`
  return `${Math.round(miles).toLocaleString()} mi`
}

export function formatDuration(seconds: number): string {
  const minutes = Math.round(seconds / 60)
  const hours = Math.floor(minutes / 60)
  const rest = minutes % 60
  if (hours === 0) return `${rest}m`
  return `${hours}h ${rest.toString().padStart(2, '0')}m`
}

export function formatWeight(lbs: number): string {
  return `${lbs.toLocaleString()} lb`
}

/** "Fri 14:05" in the viewer's local time zone. */
export function formatClock(value: string | number | Date): string {
  return format(new Date(value), 'EEE HH:mm')
}

/** "Fri, Dec 11 · 14:05" in the viewer's local time zone. */
export function formatDateTime(value: string | number | Date): string {
  return format(new Date(value), 'EEE, MMM d · HH:mm')
}

/** Value for an <input type="datetime-local">. */
export function toLocalInputValue(date: Date): string {
  return format(date, "yyyy-MM-dd'T'HH:mm")
}

/** The next quarter hour from now, a sensible default departure. */
export function nextQuarterHour(now: Date = new Date()): Date {
  const date = new Date(now)
  date.setSeconds(0, 0)
  date.setMinutes(Math.ceil((date.getMinutes() + 1) / 15) * 15)
  return date
}

export function timeZoneAbbreviation(): string {
  return new Intl.DateTimeFormat(undefined, { timeZoneName: 'short' })
    .formatToParts(new Date())
    .find((part) => part.type === 'timeZoneName')?.value ?? 'local'
}
