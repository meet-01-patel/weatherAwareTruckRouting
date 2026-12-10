import { CircleCheck, TriangleAlert } from 'lucide-react'
import type { ReactNode } from 'react'
import { formatDateTime, formatMiles, formatWeight, timeZoneAbbreviation } from '../lib/format'
import type { AnalyzeResponse } from '../services/api'
import RouteSummaryCard from './RouteSummaryCard'

interface RouteResultsProps {
  analysis: AnalyzeResponse
  selectedRouteId: string | null
  onSelectRoute: (routeId: string) => void
}

export default function RouteResults({ analysis, selectedRouteId, onSelectRoute }: RouteResultsProps) {
  const shortName = (label: string) => label.split(',')[0]
  const fastestId = analysis.routes.reduce((best, route) =>
    route.summary.duration_seconds < best.summary.duration_seconds ? route : best,
  ).id

  return (
    <section aria-labelledby="results-heading" className="space-y-3">
      <div>
        <h2 id="results-heading" className="text-sm font-semibold text-slate-900">
          {analysis.routes.length} route{analysis.routes.length === 1 ? '' : 's'} · {shortName(analysis.origin.label)} →{' '}
          {shortName(analysis.destination.label)}
        </h2>
        <p className="text-xs text-slate-500">
          Departing {formatDateTime(analysis.departure_time)} · {formatWeight(analysis.load_weight_lbs)} · checkpoint every{' '}
          {analysis.sample_interval_miles} mi
        </p>
      </div>

      <Recommendation analysis={analysis} />

      <ol className="space-y-2.5">
        {analysis.routes.map((route) => (
          <li key={route.id}>
            <RouteSummaryCard
              route={route}
              selected={route.id === selectedRouteId}
              fastest={route.id === fastestId}
              onSelect={onSelectRoute}
            />
          </li>
        ))}
      </ol>

      <p className="text-[11px] text-slate-400">
        Times in {timeZoneAbbreviation()}. Routing by {analysis.routing_provider === 'mapbox' ? 'Mapbox' : 'OSRM'}; ranked by
        Severe/No Travel miles, then High-risk miles, average risk and drive time.
        {analysis.routes.some((r) => r.source === 'detour')
          ? ' Some options were found by routing through a point off the main corridor.'
          : ''}
      </p>
    </section>
  )
}

function Recommendation({ analysis }: { analysis: AnalyzeResponse }) {
  const best = analysis.routes[0]
  const { no_travel_miles: noTravel, severe_miles: severe } = best.summary

  if (noTravel > 0) {
    return (
      <Callout tone="danger" title={`Every route crosses No Travel conditions (${best.name}: ${formatMiles(noTravel)})`}>
        Consider delaying departure or reducing the load. Scrub the forecast slider to find a safer window.
      </Callout>
    )
  }
  if (severe > 0) {
    return (
      <Callout tone="warning" title={`${best.name} is safest, but still has ${formatMiles(severe)} of Severe weather`}>
        {best.ranking_reason}
      </Callout>
    )
  }
  return (
    <Callout tone="success" title={`${best.name} is recommended`}>
      {best.ranking_reason}
    </Callout>
  )
}

const TONES = {
  success: { box: 'border-emerald-200 bg-emerald-50 text-emerald-900', icon: CircleCheck, iconClass: 'text-emerald-600' },
  warning: { box: 'border-amber-200 bg-amber-50 text-amber-900', icon: TriangleAlert, iconClass: 'text-amber-600' },
  danger: { box: 'border-purple-200 bg-purple-50 text-purple-900', icon: TriangleAlert, iconClass: 'text-purple-700' },
} as const

function Callout({ tone, title, children }: { tone: keyof typeof TONES; title: string; children: ReactNode }) {
  const { box, icon: Icon, iconClass } = TONES[tone]
  return (
    <div className={`flex gap-2.5 rounded-xl border p-3 ${box}`} role="status">
      <Icon className={`mt-0.5 size-4 shrink-0 ${iconClass}`} aria-hidden />
      <div className="text-sm">
        <p className="font-semibold">{title}</p>
        {children && <p className="mt-0.5 text-xs opacity-90">{children}</p>}
      </div>
    </div>
  )
}
