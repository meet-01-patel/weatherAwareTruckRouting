import type { LonLat, RouteOption } from '../services/api'
import { cumulativeMiles, pointAtMiles } from './geo'

export interface TruckTrack {
  coords: LonLat[]
  cum: number[]
  etaMs: number[]
  miles: number[]
  totalMiles: number
}

export type TruckStatus = 'waiting' | 'driving' | 'arrived'

export interface TruckPosition {
  position: LonLat
  miles: number
  status: TruckStatus
}

/** Precomputed lookup from time to position along a route. */
export function buildTrack(route: RouteOption): TruckTrack {
  const coords = route.geometry.coordinates as LonLat[]
  const raw = cumulativeMiles(coords)
  // Scale the display geometry to the route's reported distance so checkpoint miles line up.
  const scale = raw[raw.length - 1] > 0 ? route.summary.distance_miles / raw[raw.length - 1] : 1
  return {
    coords,
    cum: raw.map((m) => m * scale),
    etaMs: route.checkpoints.map((cp) => new Date(cp.eta).getTime()),
    miles: route.checkpoints.map((cp) => cp.distance_miles),
    totalMiles: route.summary.distance_miles,
  }
}

/** Where the truck is at `timeMs`, interpolating between checkpoint ETAs (which carry real segment speeds). */
export function truckPositionAt(track: TruckTrack, timeMs: number): TruckPosition {
  const { etaMs, miles } = track
  const last = etaMs.length - 1
  let distance: number
  let status: TruckStatus
  if (timeMs < etaMs[0]) {
    distance = 0
    status = 'waiting'
  } else if (timeMs >= etaMs[last]) {
    distance = track.totalMiles
    status = 'arrived'
  } else {
    let i = 0
    while (i < last - 1 && etaMs[i + 1] <= timeMs) i++
    const span = etaMs[i + 1] - etaMs[i]
    const t = span > 0 ? (timeMs - etaMs[i]) / span : 0
    distance = miles[i] + (miles[i + 1] - miles[i]) * t
    status = 'driving'
  }
  return { position: pointAtMiles(track.coords, track.cum, distance), miles: distance, status }
}
