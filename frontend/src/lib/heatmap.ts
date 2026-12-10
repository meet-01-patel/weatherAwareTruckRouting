import type { ExpressionSpecification } from 'maplibre-gl'
import type { FeatureCollection, Point } from 'geojson'
import type { HeatmapResponse, RiskLevel } from '../services/api'
import { RISK } from './risk'

export type HeatmapFrame = FeatureCollection<Point, { w: number }>

/**
 * Returns a function that builds the heatmap's point features for any
 * fractional forecast hour, blending linearly between the two surrounding
 * hourly frames. Playback therefore glides smoothly instead of stepping once
 * an hour. All the data is already on the client, so no request is made per frame.
 */
export function createFrameBuilder(heatmap: HeatmapResponse): (hour: number) => HeatmapFrame {
  const geometries: Point[] = heatmap.points.map((coordinates) => ({ type: 'Point', coordinates }))
  const lastFrame = heatmap.intensity.length - 1

  return (hour: number) => {
    const clamped = Math.min(Math.max(hour, 0), lastFrame)
    const i = Math.min(Math.floor(clamped), Math.max(lastFrame - 1, 0))
    const t = clamped - i
    const a = heatmap.intensity[i]
    const b = heatmap.intensity[Math.min(i + 1, lastFrame)]
    return {
      type: 'FeatureCollection',
      features: geometries.map((geometry, p) => ({
        type: 'Feature',
        geometry,
        properties: { w: a[p] * (1 - t) + b[p] * t },
      })),
    }
  }
}

/**
 * Heatmap frames sit on whole UTC hours, starting at the departure rounded
 * down. The timeline starts at the exact departure, so frame = hour + offset.
 */
export function frameOffset(heatmap: HeatmapResponse, departureMs: number): number {
  return (departureMs - new Date(heatmap.start_time).getTime()) / 3_600_000
}

/** Worst level anywhere on the corridor at a (fractional) frame index. */
export function peakLevelAt(heatmap: HeatmapResponse, hour: number): RiskLevel {
  const index = Math.min(Math.max(Math.floor(hour), 0), heatmap.peak_level.length - 1)
  return heatmap.peak_level[index]
}

/**
 * Kernel radius that grows with zoom: 1.5× the grid spacing in pixels.
 * MapLibre's world is 512 px wide at zoom 0, and the radius is capped from
 * zoom 8 to bound GPU fill cost.
 *
 * MapLibre's kernel is a Gaussian with σ = radius / 3, peaking at
 * 0.399 × weight × intensity. On this grid (latitude spacing ≈ 1.3× longitude
 * spacing in Mercator), a 1.5× radius with HEATMAP_INTENSITY = 2 gives
 * density ≈ 0.96 × the point weight in uniform areas, and ≈ 0.86 × for a
 * lone hot point. Density therefore reads directly as risk intensity on the
 * colour ramp below, and a single Moderate cell is not averaged away by its
 * calm neighbours, as it would be with a wider kernel.
 */
export function heatmapRadius(spacingDeg: number): ExpressionSpecification {
  const radiusAtZoom0 = 1.5 * spacingDeg * (512 / 360)
  return ['interpolate', ['exponential', 2], ['zoom'], 0, radiusAtZoom0, 8, radiusAtZoom0 * 256]
}

export const HEATMAP_INTENSITY = 2

const rgba = (hex: string, alpha: number) => {
  const n = Number.parseInt(hex.slice(1), 16)
  return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${alpha})`
}

/**
 * Density → colour on the routes' 1–5 scale. Intensity bands are
 * Low < 0.2 ≤ Moderate < 0.4 ≤ High < 0.6 ≤ Severe < 0.8 ≤ No Travel.
 */
export const heatmapColor: ExpressionSpecification = [
  'interpolate',
  ['linear'],
  ['heatmap-density'],
  0, rgba(RISK[1].color, 0),
  0.04, rgba(RISK[1].color, 0.18),
  0.15, rgba(RISK[1].color, 0.42),
  0.21, rgba(RISK[2].color, 0.62),
  0.41, rgba(RISK[3].color, 0.7),
  0.61, rgba(RISK[4].color, 0.78),
  0.81, rgba(RISK[5].color, 0.85),
]
