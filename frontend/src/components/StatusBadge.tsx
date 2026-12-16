import { statusOf } from '../lib/steps'
import { Badge } from './ui'

export function StatusBadge({ state, details }: { state: string; details?: Record<string, unknown> }) {
  const { label, tone } = statusOf(state, details)
  return <Badge tone={tone}>{label}</Badge>
}
