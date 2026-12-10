import { Layers } from 'lucide-react'
import { RISK, RISK_LEVELS } from '../lib/risk'

interface MapLegendProps {
  heatmapAvailable: boolean
  heatmapVisible: boolean
  onToggleHeatmap: (visible: boolean) => void
}

export default function MapLegend({ heatmapAvailable, heatmapVisible, onToggleHeatmap }: MapLegendProps) {
  return (
    <div className="absolute top-3 left-3 z-10 rounded-xl bg-white/95 p-2.5 text-xs shadow-md ring-1 ring-slate-900/10 backdrop-blur sm:p-3">
      <p className="mb-1.5 font-semibold text-slate-700 max-sm:hidden">Risk level</p>
      {/* Compact scale on phones, where the full list would cover the map. */}
      <div className="flex items-center gap-1.5 text-slate-600 sm:hidden">
        <span className="flex gap-0.5" aria-hidden>
          {RISK_LEVELS.map((level) => (
            <span key={level} className="h-2 w-3 rounded-sm" style={{ backgroundColor: RISK[level].color }} />
          ))}
        </span>
        Low → No Travel
      </div>
      <ul className="space-y-1 max-sm:hidden">
        {RISK_LEVELS.map((level) => (
          <li key={level} className="flex items-center gap-2 text-slate-600">
            <span className="h-1.5 w-5 rounded-full" style={{ backgroundColor: RISK[level].color }} aria-hidden />
            {RISK[level].label}
          </li>
        ))}
        <li className="flex items-center gap-2 pt-0.5 text-slate-500">
          <span className="w-5 border-t-2 border-dashed border-slate-400" aria-hidden />
          Other routes
        </li>
      </ul>
      {heatmapAvailable && (
        <label className="mt-2 flex cursor-pointer items-center gap-2 border-t border-slate-200 pt-2 text-slate-700">
          <input
            type="checkbox"
            checked={heatmapVisible}
            onChange={(event) => onToggleHeatmap(event.target.checked)}
            className="accent-sky-600"
          />
          <Layers className="size-3.5" aria-hidden /> Weather heatmap
        </label>
      )}
    </div>
  )
}
