import type { DemoDrive, DriveContext } from '@/lib/demo/types'
import { DrivePicker } from './drive-picker'
export function EmptyState({ drives, selected, onToggle, fixture = true }: { drives: readonly DemoDrive[]; selected: DriveContext[]; onToggle: (drive: DemoDrive) => void; fixture?: boolean }) {
  return <div className="mx-auto flex w-full max-w-xl flex-col items-start gap-8 py-10 sm:py-16">
    <div className="flex flex-col gap-3"><h2 className="text-balance text-2xl font-semibold tracking-tight sm:text-[28px]">What would you like to investigate?</h2><p className="leading-relaxed text-muted-foreground">Ask a general question, or attach one or more demo drives below. Selecting drives only adds context.</p></div>
    <DrivePicker drives={drives} selected={selected} onToggle={onToggle} fixture={fixture} />
    <p className="text-xs leading-relaxed text-muted-foreground">{fixture ? 'Invented frontend fixtures and prepared responses. No backend connection.' : 'Stored outcome-curated demo sample. Scripted HTTP responses; no real LLM.'} Model flags do not establish recorded failures or physical diagnoses.</p>
  </div>
}
