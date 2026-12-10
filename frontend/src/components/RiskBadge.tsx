import { RISK } from '../lib/risk'
import type { RiskLevel } from '../services/api'

interface RiskBadgeProps {
  level: RiskLevel
  size?: 'sm' | 'md'
  prefix?: string
}

export default function RiskBadge({ level, size = 'sm', prefix }: RiskBadgeProps) {
  const meta = RISK[level]
  const sizing = size === 'sm' ? 'px-2 py-0.5 text-xs' : 'px-2.5 py-1 text-sm'
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full font-medium ring-1 ring-inset ${meta.badge} ${sizing}`}>
      <span className={`size-2 rounded-full ${meta.dot}`} aria-hidden />
      {prefix}
      {meta.label}
    </span>
  )
}
