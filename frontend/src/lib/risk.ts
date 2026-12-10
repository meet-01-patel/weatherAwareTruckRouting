import type { ExpressionSpecification } from 'maplibre-gl'
import type { Checkpoint, RiskLevel } from '../services/api'

export const RISK_LEVELS: readonly RiskLevel[] = [1, 2, 3, 4, 5]

interface RiskMeta {
  label: string
  color: string
  /** Tailwind classes, written out in full so Tailwind can find them. */
  badge: string
  dot: string
  text: string
}

export const RISK: Record<RiskLevel, RiskMeta> = {
  1: { label: 'Low', color: '#16a34a', badge: 'bg-green-50 text-green-800 ring-green-600/25', dot: 'bg-green-600', text: 'text-green-700' },
  2: { label: 'Moderate', color: '#eab308', badge: 'bg-yellow-50 text-yellow-800 ring-yellow-600/30', dot: 'bg-yellow-500', text: 'text-yellow-700' },
  3: { label: 'High', color: '#f97316', badge: 'bg-orange-50 text-orange-800 ring-orange-600/25', dot: 'bg-orange-500', text: 'text-orange-700' },
  4: { label: 'Severe', color: '#dc2626', badge: 'bg-red-50 text-red-800 ring-red-600/25', dot: 'bg-red-600', text: 'text-red-700' },
  5: { label: 'No Travel', color: '#7e22ce', badge: 'bg-purple-50 text-purple-800 ring-purple-600/25', dot: 'bg-purple-700', text: 'text-purple-700' },
}

/** MapLibre expression: color a feature by its `risk_level` property. */
export const riskColorExpression: ExpressionSpecification = [
  'match',
  ['get', 'risk_level'],
  1, RISK[1].color,
  2, RISK[2].color,
  3, RISK[3].color,
  4, RISK[4].color,
  5, RISK[5].color,
  '#64748b',
]

export interface RiskRun {
  level: RiskLevel
  startMiles: number
  endMiles: number
}

/** Merge consecutive checkpoints with the same level into runs along the route. */
export function riskRuns(checkpoints: Checkpoint[]): RiskRun[] {
  const runs: RiskRun[] = []
  for (const cp of checkpoints) {
    const last = runs.at(-1)
    if (last && last.level === cp.risk.level) {
      last.endMiles = cp.segment_end_miles
    } else if (cp.segment_miles > 0 || runs.length === 0) {
      runs.push({ level: cp.risk.level, startMiles: cp.segment_start_miles, endMiles: cp.segment_end_miles })
    }
  }
  return runs
}

/** Level implied by a heatmap intensity in [0, 1). */
export function levelFromIntensity(intensity: number): RiskLevel {
  return Math.min(5, Math.floor(intensity * 5 + 1e-9) + 1) as RiskLevel
}
