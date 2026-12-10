import { BadgeCheck } from 'lucide-react'
import { memo, useMemo } from 'react'
import { formatClock, formatDuration, formatMiles } from '../lib/format'
import { RISK, riskRuns, type RiskRun } from '../lib/risk'
import type { RouteOption } from '../services/api'
import RiskBadge from './RiskBadge'

interface RouteSummaryCardProps {
  route: RouteOption
  selected: boolean
  fastest: boolean
  onSelect: (routeId: string) => void
}

function RouteSummaryCard({ route, selected, fastest, onSelect }: RouteSummaryCardProps) {
  const summary = route.summary
  const runs = useMemo(() => riskRuns(route.checkpoints), [route.checkpoints])

  return (
    <button
      type="button"
      onClick={() => onSelect(route.id)}
      aria-pressed={selected}
      className={`block w-full rounded-xl border bg-white p-3.5 text-left transition focus-visible:ring-2 focus-visible:ring-sky-500 focus-visible:outline-none ${
        selected ? 'border-sky-500 shadow-md ring-2 ring-sky-500/20' : 'border-slate-200 hover:border-slate-300 hover:shadow-sm'
      }`}
    >
      <span className="flex items-start justify-between gap-2">
        <span className="min-w-0">
          <span className="flex flex-wrap items-center gap-2">
            <span className="text-sm font-semibold text-slate-900">{route.name}</span>
            {route.recommended && (
              <span className="inline-flex items-center gap-1 rounded-full bg-emerald-600 px-2 py-0.5 text-[11px] font-semibold text-white">
                <BadgeCheck className="size-3.5" aria-hidden /> Recommended
              </span>
            )}
            {fastest && !route.recommended && (
              <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600">Fastest</span>
            )}
          </span>
          {route.via && <span className="mt-0.5 block truncate text-xs text-slate-500">via {route.via}</span>}
        </span>
        <RiskBadge level={summary.max_risk} prefix="Worst: " />
      </span>

      <span className="mt-3 grid grid-cols-4 gap-2">
        <Metric label="Distance" value={formatMiles(summary.distance_miles)} />
        <Metric label="Drive time" value={formatDuration(summary.duration_seconds)} />
        <Metric label="Arrives" value={formatClock(summary.arrival_time)} />
        <Metric label="Avg risk" value={summary.avg_risk.toFixed(2)} />
      </span>

      <RiskStrip runs={runs} totalMiles={summary.distance_miles} />

      <span className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-xs text-slate-600">
        <Exposure label="Severe / No Travel" miles={summary.severe_miles} className={RISK[4].text} />
        <Exposure label="High" miles={summary.high_miles} className={RISK[3].text} />
        <Exposure label="Moderate" miles={summary.risk_breakdown.moderate} className={RISK[2].text} />
      </span>
    </button>
  )
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <span className="block">
      <span className="block text-[11px] text-slate-500">{label}</span>
      <span className="block text-sm font-semibold text-slate-800 tabular-nums">{value}</span>
    </span>
  )
}

function Exposure({ label, miles, className }: { label: string; miles: number; className: string }) {
  return (
    <span>
      {label}:{' '}
      <span className={`font-semibold tabular-nums ${miles > 0 ? className : 'text-slate-400'}`}>{formatMiles(miles)}</span>
    </span>
  )
}

/** Risk along the route, left (origin) to right (destination). */
function RiskStrip({ runs, totalMiles }: { runs: RiskRun[]; totalMiles: number }) {
  return (
    <span className="mt-3 block">
      <span className="flex h-2.5 w-full overflow-hidden rounded-full bg-slate-100" role="img" aria-label="Risk along the route">
        {runs.map((run) => (
          <span
            key={run.startMiles}
            className="h-full"
            style={{
              width: `${((run.endMiles - run.startMiles) / Math.max(totalMiles, 1)) * 100}%`,
              backgroundColor: RISK[run.level].color,
            }}
            title={`Miles ${Math.round(run.startMiles)}–${Math.round(run.endMiles)}: ${RISK[run.level].label}`}
          />
        ))}
      </span>
      <span className="mt-1 flex justify-between text-[10px] text-slate-400">
        <span>Origin</span>
        <span>Destination</span>
      </span>
    </span>
  )
}

export default memo(RouteSummaryCard)
