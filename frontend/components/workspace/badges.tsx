import { cn } from '@/lib/utils'
import { STATUS_META } from '@/lib/demo/cases'
import type { CaseStatus } from '@/lib/demo/types'

const TONES = {
  danger: 'bg-danger-soft text-danger',
  warning: 'bg-warning-soft text-warning',
  neutral: 'bg-stone text-muted-foreground',
  ok: 'bg-ok-soft text-ok',
} as const

export function StatusBadge({ status, className }: { status: CaseStatus; className?: string }) {
  const meta = STATUS_META[status]
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-xs font-medium',
        TONES[meta.tone],
        className,
      )}
    >
      <span className="size-1.5 rounded-full bg-current" aria-hidden="true" />
      {meta.label}
    </span>
  )
}

export function DataTag({
  kind,
  className,
}: {
  kind: 'historical' | 'simulated' | 'sample'
  className?: string
}) {
  const label =
    kind === 'historical' ? 'Historical demo' : kind === 'simulated' ? 'Simulated record' : 'Sample data'
  return (
    <span
      className={cn(
        'inline-flex items-center rounded-md border px-1.5 py-px text-[11px] font-medium tracking-wide',
        kind === 'simulated'
          ? 'border-[#d9d0e8] bg-lavender text-[#4f4566]'
          : 'border-[#cfd9e1] bg-mist text-[#3d4a57]',
        className,
      )}
    >
      {label}
    </span>
  )
}
