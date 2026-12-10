import { Info } from 'lucide-react'
import { RISK, RISK_LEVELS } from '../lib/risk'

const THRESHOLDS: Record<number, [string, string, string]> = {
  1: ['< 25 mph', '< 0.10 in/hr', '< 0.5 in/hr'],
  2: ['25–34', '0.10–0.25', '0.5–1.0'],
  3: ['35–44', '0.26–0.50', '1.1–2.0'],
  4: ['45–54', '0.51–1.00', '2.1–3.0'],
  5: ['≥ 55', '> 1.00', '> 3.0'],
}

/** The scoring rules, so drivers can see why a checkpoint got its level. */
export default function RiskRules() {
  return (
    <details className="group rounded-xl border border-slate-200 text-xs">
      <summary className="flex cursor-pointer list-none items-center gap-2 px-3 py-2 font-medium text-slate-700 select-none">
        <Info className="size-3.5 text-slate-400" aria-hidden />
        How risk is scored
        <span className="ml-auto text-slate-400 group-open:rotate-90">›</span>
      </summary>
      <div className="space-y-2 border-t border-slate-100 px-3 py-2 text-slate-600">
        <p>Each checkpoint takes the worst of wind, rain and snow at its ETA:</p>
        <table className="w-full text-left tabular-nums">
          <thead className="text-slate-400">
            <tr>
              <th className="py-0.5 font-medium">Level</th>
              <th className="font-medium">Wind</th>
              <th className="font-medium">Rain</th>
              <th className="font-medium">Snow</th>
            </tr>
          </thead>
          <tbody>
            {RISK_LEVELS.map((level) => (
              <tr key={level} className="border-t border-slate-100">
                <td className="py-0.5">
                  <span className="inline-flex items-center gap-1.5">
                    <span className={`size-2 rounded-full ${RISK[level].dot}`} aria-hidden />
                    {RISK[level].label}
                  </span>
                </td>
                {THRESHOLDS[level].map((value, i) => (
                  <td key={i}>{value}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
        <p>
          <span className="font-medium text-slate-700">Load overrides:</span> wind 45–54 mph with more than 30,000 lb is
          No Travel; wind 35–44 mph with more than 40,000 lb is Severe.
        </p>
        <p>
          <span className="font-medium text-slate-700">Ranking:</span> routes without No Travel come first, then fewest
          Severe/No Travel miles, fewest High miles, lowest average risk, shortest time.
        </p>
      </div>
    </details>
  )
}
