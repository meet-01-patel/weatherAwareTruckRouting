import type { LucideIcon } from 'lucide-react'
import { Clock, CloudRain, Snowflake, Thermometer, Wind } from 'lucide-react'
import type { ReactNode } from 'react'
import { formatClock, formatDuration } from '../lib/format'
import { RISK } from '../lib/risk'
import type { Checkpoint, RiskLevel } from '../services/api'
import RiskBadge from './RiskBadge'

interface CheckpointPopupProps {
  checkpoint: Checkpoint
  routeName: string
  departureTime: string
  isDestination: boolean
}

export default function CheckpointPopup({ checkpoint, routeName, departureTime, isDestination }: CheckpointPopupProps) {
  const { weather, risk } = checkpoint
  const elapsedSeconds = (new Date(checkpoint.eta).getTime() - new Date(departureTime).getTime()) / 1000
  const place =
    checkpoint.index === 0 ? 'Origin' : isDestination ? 'Destination' : `Mile ${Math.round(checkpoint.distance_miles)}`

  return (
    <div className="w-64 text-slate-800">
      <div className="flex items-start justify-between gap-2">
        <div>
          <p className="text-xs text-slate-500">{routeName}</p>
          <p className="text-sm font-semibold">{place}</p>
        </div>
        <RiskBadge level={risk.level} />
      </div>

      <p className="mt-2 flex items-center gap-1.5 text-xs text-slate-600">
        <Clock className="size-3.5" aria-hidden />
        ETA <span className="font-semibold text-slate-800">{formatClock(checkpoint.eta)}</span>
        <span className="text-slate-400">(+{formatDuration(elapsedSeconds)})</span>
      </p>

      <dl className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1.5 text-xs">
        <Reading icon={Wind} label="Wind" level={risk.factors.wind}>
          {weather.wind_mph.toFixed(0)} mph <span className="text-slate-400">gust {weather.wind_gust_mph.toFixed(0)}</span>
        </Reading>
        <Reading icon={CloudRain} label="Rain" level={risk.factors.rain}>
          {weather.rain_in.toFixed(2)} in/hr
        </Reading>
        <Reading icon={Snowflake} label="Snow" level={risk.factors.snow}>
          {weather.snow_in.toFixed(2)} in/hr
        </Reading>
        <Reading icon={Thermometer} label="Temp" level={null}>
          {weather.temp_f === null ? '–' : `${weather.temp_f.toFixed(0)}°F`}
        </Reading>
      </dl>

      {risk.level > 1 && (
        <ul className="mt-2 space-y-0.5 border-t border-slate-100 pt-2 text-xs text-slate-600">
          {risk.reasons.map((reason) => (
            <li key={reason} className="flex gap-1.5">
              <span aria-hidden>•</span>
              {reason}
            </li>
          ))}
        </ul>
      )}
      <p className="mt-2 text-[10px] text-slate-400">Open-Meteo forecast for the {formatClock(weather.forecast_hour)} hour</p>
    </div>
  )
}

function Reading({
  icon: Icon,
  label,
  level,
  children,
}: {
  icon: LucideIcon
  label: string
  level: RiskLevel | null
  children: ReactNode
}) {
  return (
    <div className="flex items-center gap-1.5">
      <Icon className={`size-3.5 shrink-0 ${level && level > 1 ? RISK[level].text : 'text-slate-400'}`} aria-hidden />
      <dt className="sr-only">{label}</dt>
      <dd className={level && level > 1 ? `font-semibold ${RISK[level].text}` : ''}>{children}</dd>
    </div>
  )
}
