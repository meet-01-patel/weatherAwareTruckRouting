import type { LonLat } from '../services/api'

const EARTH_RADIUS_MILES = 3958.7613
const toRad = (deg: number) => (deg * Math.PI) / 180

export function haversineMiles(a: LonLat, b: LonLat): number {
  const dLat = toRad(b[1] - a[1])
  const dLon = toRad(b[0] - a[0])
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(toRad(a[1])) * Math.cos(toRad(b[1])) * Math.sin(dLon / 2) ** 2
  return 2 * EARTH_RADIUS_MILES * Math.asin(Math.min(1, Math.sqrt(h)))
}

export function cumulativeMiles(coords: LonLat[]): number[] {
  const result = [0]
  for (let i = 1; i < coords.length; i++) result.push(result[i - 1] + haversineMiles(coords[i - 1], coords[i]))
  return result
}

/** Point at `miles` along a polyline whose cumulative distances are `cum`. */
export function pointAtMiles(coords: LonLat[], cum: number[], miles: number): LonLat {
  const total = cum[cum.length - 1]
  const target = Math.min(Math.max(miles, 0), total)
  let lo = 0
  let hi = cum.length - 1
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1
    if (cum[mid] <= target) lo = mid
    else hi = mid
  }
  const span = cum[hi] - cum[lo]
  const t = span > 0 ? (target - cum[lo]) / span : 0
  return [coords[lo][0] + (coords[hi][0] - coords[lo][0]) * t, coords[lo][1] + (coords[hi][1] - coords[lo][1]) * t]
}

export type Bounds = [LonLat, LonLat]

export function boundsOf(lines: LonLat[][]): Bounds {
  let minLon = Infinity
  let minLat = Infinity
  let maxLon = -Infinity
  let maxLat = -Infinity
  for (const line of lines) {
    for (const [lon, lat] of line) {
      minLon = Math.min(minLon, lon)
      maxLon = Math.max(maxLon, lon)
      minLat = Math.min(minLat, lat)
      maxLat = Math.max(maxLat, lat)
    }
  }
  return [
    [minLon, minLat],
    [maxLon, maxLat],
  ]
}
