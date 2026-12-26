import type { IncidentStatus, Priority, ResourceStatus } from '../api/types'
import { FINAL_STATUSES, priorityLabel, resourceStatusLabel, statusLabel } from '../lib/labels'

/* One shape per priority, the same in lists, map and charts. The shape carries the
   meaning on its own; colour only makes it faster to find. */
export const PRIORITY_SHAPES: Record<Priority, string> = {
  critical: 'M8 1 15.5 14.5H.5Z',
  high: 'M8 .8 15.2 8 8 15.2.8 8Z',
  medium: 'M2 2h12v12H2Z',
  low: 'M8 2a6 6 0 1 1 0 12A6 6 0 1 1 8 2Z',
}

const TEXT: Record<Priority, string> = {
  critical: 'text-critical',
  high: 'text-high',
  medium: 'text-medium',
  low: 'text-low',
}

export function PriorityMark({ priority, size = 13 }: { priority: Priority; size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 16 16"
      role="img"
      aria-label={`Prioridad ${priorityLabel[priority].toLowerCase()}`}
      className="shrink-0"
      style={{ fill: `var(--mark-${priority})` }}
    >
      <path d={PRIORITY_SHAPES[priority]} />
    </svg>
  )
}

export function PriorityTag({ priority }: { priority: Priority }) {
  return (
    <span className={`inline-flex items-center gap-1.5 font-medium ${TEXT[priority]}`}>
      <span aria-hidden className="flex">
        <PriorityMark priority={priority} />
      </span>
      {priorityLabel[priority]}
    </span>
  )
}

export function StatusTag({ status }: { status: IncidentStatus }) {
  const waiting = status === 'received' || status === 'pending'
  const style = FINAL_STATUSES.includes(status)
    ? 'text-muted border-line'
    : waiting
      ? 'border-line-strong'
      : 'border-transparent bg-accent-soft text-accent'
  return (
    <span
      className={`inline-block rounded-sm border px-1.5 text-[13px] whitespace-nowrap ${style}`}
    >
      {statusLabel[status]}
    </span>
  )
}

const RESOURCE_DOT: Record<ResourceStatus, string> = {
  available: 'bg-good',
  assigned: 'bg-accent',
  on_scene: 'bg-accent ring-2 ring-accent/40',
  maintenance: 'border-2 border-muted',
  out_of_service: 'border-2 border-critical',
}

export function ResourceStatusTag({ status }: { status: ResourceStatus }) {
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
      <span aria-hidden className={`size-2 rounded-full ${RESOURCE_DOT[status]}`} />
      {resourceStatusLabel[status]}
    </span>
  )
}
