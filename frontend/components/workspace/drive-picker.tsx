import type { DemoDrive, DriveContext } from '@/lib/demo/types'
import { cn } from '@/lib/utils'
export function DrivePicker({ drives, selected, onToggle, fixture = true }: { drives: readonly DemoDrive[]; selected: DriveContext[]; onToggle: (drive: DemoDrive) => void; fixture?: boolean }) {
  return <fieldset className="min-w-0"><legend className="mb-3 text-sm text-muted-foreground">{fixture ? 'Optional frontend fixtures' : 'Stored demo drives'} · 15 May 2026</legend>
    <div className="grid gap-2 sm:grid-cols-2">{drives.map(d => <label key={d.driveId} className={cn('flex cursor-pointer items-start gap-3 rounded-xl border border-border bg-card px-4 py-3.5 text-sm transition-colors hover:border-periwinkle/60 hover:bg-white', selected.some(c => c.driveId === d.driveId) && 'border-periwinkle bg-lavender/50')}>
      <input type="checkbox" disabled={selected.length >= 10 && !selected.some(c => c.driveId === d.driveId)} checked={selected.some(c => c.driveId === d.driveId)} onChange={() => onToggle(d)} aria-label={`Select ${d.serial}`} className="mt-1 shrink-0 accent-[var(--primary)] focus-visible:outline-2 focus-visible:outline-offset-2" />
      <span className="min-w-0"><span className="block font-mono font-medium">{d.serial}</span><span className="block text-muted-foreground">{d.model}</span><span data-model-flag={d.flagged === null ? 'unknown' : d.flagged ? 'flagged' : 'unflagged'} className="block">{d.flagged === null ? 'Flag state unknown' : d.flagged ? 'Model-flagged' : 'Not model-flagged'}</span><time className="text-xs text-muted-foreground" dateTime={d.predictionDate}>{d.predictionDate}</time></span>
    </label>)}</div></fieldset>
}
