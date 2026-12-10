import { Flag, LoaderCircle, Pause, Play, RotateCcw, Truck } from 'lucide-react'
import { memo, useMemo } from 'react'
import { useClockState } from '../hooks/useForecastClock'
import { PLAYBACK_SPEEDS, type ForecastClock } from '../lib/forecastClock'
import { formatDateTime, formatMiles, HOUR_MS } from '../lib/format'
import { frameOffset, peakLevelAt } from '../lib/heatmap'
import { RISK } from '../lib/risk'
import { buildTrack, truckPositionAt } from '../lib/truck'
import type { HeatmapResponse, RouteOption } from '../services/api'
import RiskBadge from './RiskBadge'

interface ForecastSliderProps {
  clock: ForecastClock
  startMs: number
  route: RouteOption | null
  heatmap: HeatmapResponse | undefined
  heatmapStatus: 'pending' | 'error' | 'success'
  heatmapError: string | null
  onRetryHeatmap: () => void
}

const TICKS = [0, 12, 24, 36, 48]

/** 0–48 h forecast timeline with play/pause; drives the heatmap and the truck marker. */
export default function ForecastSlider({
  clock,
  startMs,
  route,
  heatmap,
  heatmapStatus,
  heatmapError,
  onRetryHeatmap,
}: ForecastSliderProps) {
  const { hour, playing, speed } = useClockState(clock)
  const track = useMemo(() => (route ? buildTrack(route) : null), [route])
  const time = startMs + hour * HOUR_MS
  const offset = heatmap ? frameOffset(heatmap, startMs) : 0
  const truck = track ? truckPositionAt(track, time) : null
  const arrivalHour = route ? (new Date(route.summary.arrival_time).getTime() - startMs) / HOUR_MS : null

  return (
    <div className="pointer-events-none absolute inset-x-0 bottom-0 z-10 p-2 sm:p-4">
      <div className="pointer-events-auto mx-auto max-w-3xl rounded-2xl bg-white/95 p-3 shadow-xl ring-1 ring-slate-900/10 backdrop-blur sm:p-4">
        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={clock.toggle}
            className="flex size-10 shrink-0 items-center justify-center rounded-full bg-sky-600 text-white shadow transition hover:bg-sky-700 focus-visible:ring-2 focus-visible:ring-sky-500 focus-visible:ring-offset-2 focus-visible:outline-none"
            aria-label={playing ? 'Pause forecast animation' : 'Play forecast animation'}
          >
            {playing ? <Pause className="size-5" aria-hidden /> : <Play className="ml-0.5 size-5" aria-hidden />}
          </button>

          <div className="min-w-0">
            <p className="text-sm font-semibold text-slate-900 tabular-nums">{formatDateTime(time)}</p>
            <p className="text-xs text-slate-500 tabular-nums">+{hour.toFixed(1)} h after departure</p>
          </div>

          <div className="ml-auto flex items-center gap-2">
            {heatmap && <RiskBadge level={peakLevelAt(heatmap, hour + offset)} prefix="Corridor worst: " />}
            <div className="flex rounded-lg bg-slate-100 p-0.5 text-xs max-sm:hidden" role="group" aria-label="Playback speed">
              {PLAYBACK_SPEEDS.map((value) => (
                <button
                  key={value}
                  type="button"
                  onClick={() => clock.setSpeed(value)}
                  aria-pressed={speed === value}
                  className={`rounded-md px-1.5 py-0.5 font-medium tabular-nums ${
                    speed === value ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-800'
                  }`}
                >
                  {value}×
                </button>
              ))}
            </div>
            <button
              type="button"
              onClick={() => {
                clock.pause()
                clock.setHour(0)
              }}
              className="rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
              aria-label="Back to departure"
              title="Back to departure"
            >
              <RotateCcw className="size-4" aria-hidden />
            </button>
          </div>
        </div>

        <div className="relative mt-3 px-2">
          <PeakStrip heatmap={heatmap} offset={offset} hours={clock.maxHour} />
          {route && <TripSpan toHour={arrivalHour} />}
        </div>
        <input
          type="range"
          min={0}
          max={clock.maxHour}
          step={0.1}
          value={hour}
          onChange={(event) => clock.setHour(Number(event.target.value))}
          aria-label="Forecast hour"
          aria-valuetext={`${formatDateTime(time)}, ${hour.toFixed(1)} hours after departure`}
          className="mt-1 w-full cursor-pointer accent-sky-600"
        />
        <div className="flex justify-between px-2 text-[10px] text-slate-400 tabular-nums" aria-hidden>
          {TICKS.map((tick) => (
            <span key={tick}>{tick}h</span>
          ))}
        </div>

        <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
          {route && truck ? (
            <span className="flex items-center gap-1.5">
              <Truck className="size-3.5 text-slate-700" aria-hidden />
              {route.name}:{' '}
              {truck.status === 'waiting'
                ? 'not departed yet'
                : truck.status === 'arrived'
                  ? 'arrived at destination'
                  : `mile ${Math.round(truck.miles).toLocaleString()} of ${formatMiles(route.summary.distance_miles)}`}
            </span>
          ) : (
            <span />
          )}
          <HeatmapStatus status={heatmapStatus} error={heatmapError} onRetry={onRetryHeatmap} />
        </div>
      </div>
    </div>
  )
}

/** Worst corridor risk for each forecast hour; memoized so playback does not re-render it. */
const PeakStrip = memo(function PeakStrip({
  heatmap,
  offset,
  hours,
}: {
  heatmap: HeatmapResponse | undefined
  offset: number
  hours: number
}) {
  return (
    <div className="flex h-2 overflow-hidden rounded-full bg-slate-100" aria-hidden>
      {heatmap &&
        Array.from({ length: hours }, (_, i) => {
          const level = peakLevelAt(heatmap, i + offset)
          return <span key={i} className="h-full flex-1" style={{ backgroundColor: RISK[level].color, opacity: 0.85 }} />
        })}
    </div>
  )
})

/** Marks when the selected route is on the road (departure → arrival) on the timeline. */
function TripSpan({ toHour }: { toHour: number | null }) {
  if (toHour === null) return null
  const right = Math.min(100, (toHour / 48) * 100)
  return (
    <div className="absolute inset-x-2 -bottom-1.5 h-1" aria-hidden>
      <div className="absolute left-0 h-1 rounded-full bg-slate-800/70" style={{ width: `${Math.max(right, 0.5)}%` }} />
      {toHour <= 48 && (
        <Flag className="absolute -top-4 size-3 -translate-x-0.5 text-slate-700" style={{ left: `${right}%` }} />
      )}
    </div>
  )
}

function HeatmapStatus({
  status,
  error,
  onRetry,
}: {
  status: ForecastSliderProps['heatmapStatus']
  error: string | null
  onRetry: () => void
}) {
  if (status === 'pending') {
    return (
      <span className="flex items-center gap-1.5 text-slate-500">
        <LoaderCircle className="size-3.5 animate-spin" aria-hidden /> Loading 48 h corridor heatmap…
      </span>
    )
  }
  if (status === 'error') {
    return (
      <span className="text-red-600">
        Heatmap unavailable{error ? `: ${error}` : ''}{' '}
        <button type="button" onClick={onRetry} className="font-semibold underline underline-offset-2">
          Retry
        </button>
      </span>
    )
  }
  return <span className="text-slate-400 max-sm:hidden">Corridor risk heatmap · Open-Meteo hourly forecast</span>
}
