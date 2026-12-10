import { useMutation, useQuery } from '@tanstack/react-query'
import { CloudRain, LoaderCircle, Route, ShieldCheck, TriangleAlert, Truck, X } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import ForecastSlider from './components/ForecastSlider'
import MapView from './components/MapView'
import RiskRules from './components/RiskRules'
import RouteForm from './components/RouteForm'
import RouteResults from './components/RouteResults'
import { createForecastClock, type ForecastClock } from './lib/forecastClock'
import {
  analyzeRoutes,
  fetchCorridorHeatmap,
  getErrorMessage,
  type AnalyzeRequest,
  type AnalyzeResponse,
} from './services/api'

interface Analysis {
  id: number
  data: AnalyzeResponse
  clock: ForecastClock
  startMs: number
}

const HEATMAP_HOURS = 48

export default function App() {
  const [analysis, setAnalysis] = useState<Analysis | null>(null)
  const [selectedRouteId, setSelectedRouteId] = useState<string | null>(null)

  const analyze = useMutation({
    mutationFn: (request: AnalyzeRequest) => analyzeRoutes(request),
    onSuccess: (data) => {
      const clock = createForecastClock(HEATMAP_HOURS)
      setAnalysis((previous) => ({
        id: (previous?.id ?? 0) + 1,
        data,
        clock,
        startMs: new Date(data.departure_time).getTime(),
      }))
      setSelectedRouteId(data.routes.find((route) => route.recommended)?.id ?? data.routes[0]?.id ?? null)
    },
  })

  // Heatmap loads after the routes are on screen, so the map is never blocked on it.
  const heatmap = useQuery({
    queryKey: ['corridor-heatmap', analysis?.id],
    queryFn: ({ signal }) => {
      if (!analysis) throw new Error('No analysis yet')
      return fetchCorridorHeatmap(
        {
          corridors: analysis.data.routes.map((route) => route.corridor),
          departure_time: analysis.data.departure_time,
          load_weight_lbs: analysis.data.load_weight_lbs,
          hours: HEATMAP_HOURS,
        },
        signal,
      )
    },
    enabled: analysis !== null,
    staleTime: Infinity,
    retry: 1,
  })

  // Stop the previous timeline's animation loop when a new analysis replaces it.
  const clock = analysis?.clock
  useEffect(() => () => clock?.pause(), [clock])

  const selectRoute = useCallback((routeId: string) => setSelectedRouteId(routeId), [])
  const selectedRoute = analysis?.data.routes.find((route) => route.id === selectedRouteId) ?? null

  return (
    <div className="flex h-dvh flex-col bg-slate-100 text-slate-900 antialiased md:flex-row">
      <aside className="order-2 flex min-h-0 w-full flex-1 flex-col overflow-y-auto border-slate-200 bg-white md:order-1 md:h-full md:w-[420px] md:flex-none md:border-r">
        <header className="flex items-center gap-3 border-b border-slate-100 px-5 py-4">
          <span className="flex size-9 items-center justify-center rounded-xl bg-sky-600 text-white shadow-sm">
            <Truck className="size-5" aria-hidden />
          </span>
          <div>
            <h1 className="text-base leading-tight font-bold">Weather-Aware Truck Routing</h1>
            <p className="text-xs text-slate-500">The safest route, judged by the forecast where you'll be, when you'll be there</p>
          </div>
        </header>

        <div className="space-y-5 px-5 py-4">
          <RouteForm onSubmit={analyze.mutate} isSubmitting={analyze.isPending} />

          {analyze.isError && <ErrorBanner message={getErrorMessage(analyze.error)} onDismiss={analyze.reset} />}

          {analyze.isPending && !analysis && <ResultsSkeleton />}

          {analysis ? (
            <RouteResults analysis={analysis.data} selectedRouteId={selectedRouteId} onSelectRoute={selectRoute} />
          ) : (
            !analyze.isPending && <HowItWorks />
          )}

          <RiskRules />
        </div>

        <footer className="mt-auto border-t border-slate-100 px-5 py-3 text-[11px] text-slate-400">
          Weather data by{' '}
          <a href="https://open-meteo.com/" target="_blank" rel="noreferrer" className="underline underline-offset-2">
            Open-Meteo.com
          </a>{' '}
          (CC BY 4.0). Routing by Mapbox or OSRM. Not a substitute for official road and weather advisories.
        </footer>
      </aside>

      <main className="relative order-1 h-[60dvh] shrink-0 md:order-2 md:h-auto md:min-h-0 md:flex-1">
        <MapView
          analysis={analysis?.data ?? null}
          selectedRouteId={selectedRouteId}
          onSelectRoute={selectRoute}
          heatmap={heatmap.data}
          clock={analysis?.clock ?? null}
          startMs={analysis?.startMs ?? null}
        />
        {analysis && (
          <ForecastSlider
            clock={analysis.clock}
            startMs={analysis.startMs}
            route={selectedRoute}
            heatmap={heatmap.data}
            heatmapStatus={heatmap.status}
            heatmapError={heatmap.error ? getErrorMessage(heatmap.error) : null}
            onRetryHeatmap={() => void heatmap.refetch()}
          />
        )}
        {analyze.isPending && <AnalyzingOverlay />}
      </main>
    </div>
  )
}

function ErrorBanner({ message, onDismiss }: { message: string; onDismiss: () => void }) {
  return (
    <div role="alert" className="flex gap-2.5 rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-800">
      <TriangleAlert className="mt-0.5 size-4 shrink-0 text-red-600" aria-hidden />
      <p className="flex-1">{message}</p>
      <button type="button" onClick={onDismiss} className="self-start rounded p-0.5 text-red-500 hover:bg-red-100" aria-label="Dismiss error">
        <X className="size-4" aria-hidden />
      </button>
    </div>
  )
}

function AnalyzingOverlay() {
  return (
    <div className="absolute inset-0 z-20 flex items-center justify-center bg-white/40 backdrop-blur-[1px]" aria-live="polite">
      <div className="flex items-center gap-3 rounded-full bg-white px-5 py-3 text-sm font-medium text-slate-700 shadow-lg ring-1 ring-slate-900/5">
        <LoaderCircle className="size-5 animate-spin text-sky-600" aria-hidden />
        Finding routes and checking the forecast at every checkpoint…
      </div>
    </div>
  )
}

function ResultsSkeleton() {
  return (
    <div className="space-y-2.5" aria-hidden>
      <div className="h-14 animate-pulse rounded-xl bg-slate-100" />
      {[0, 1, 2].map((i) => (
        <div key={i} className="h-36 animate-pulse rounded-xl bg-slate-100" />
      ))}
    </div>
  )
}

const STEPS = [
  { icon: Route, title: 'Up to 3 routes', text: 'Alternatives from Mapbox or OSRM, plus detours when fewer come back.' },
  {
    icon: CloudRain,
    title: 'Forecast at your ETA',
    text: 'Wind, rain and snow at every checkpoint, for the hour the truck actually gets there.',
  },
  {
    icon: ShieldCheck,
    title: 'Ranked for safety',
    text: 'Fewest Severe/No Travel miles first, then High-risk miles, average risk and drive time.',
  },
]

function HowItWorks() {
  return (
    <ul className="space-y-3">
      {STEPS.map(({ icon: Icon, title, text }) => (
        <li key={title} className="flex gap-3">
          <span className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-sky-50 text-sky-700">
            <Icon className="size-4" aria-hidden />
          </span>
          <span>
            <span className="block text-sm font-medium text-slate-800">{title}</span>
            <span className="block text-xs text-slate-500">{text}</span>
          </span>
        </li>
      ))}
    </ul>
  )
}
