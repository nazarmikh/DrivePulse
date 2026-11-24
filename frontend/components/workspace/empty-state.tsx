import type { DemoDrive, DriveContext } from '@/lib/demo/types'
import { providerPresentation, type ProviderMode } from '@/lib/chat/presentation'
import { DrivePicker } from './drive-picker'
export function EmptyState({ drives, selected, onToggle, provider = 'fixture' }: { drives: readonly DemoDrive[]; selected: DriveContext[]; onToggle: (drive: DemoDrive) => void; provider?: ProviderMode }) {
  return <div className="mx-auto flex w-full max-w-xl flex-col items-start gap-8 py-10 sm:py-16">
    <div className="flex flex-col gap-3"><h2 className="text-balance text-2xl font-semibold tracking-tight sm:text-[28px]">What would you like to investigate?</h2><p className="leading-relaxed text-muted-foreground">Ask a general question, or attach one or more demo drives below. Selecting drives only adds context.</p></div>
    <DrivePicker drives={drives} selected={selected} onToggle={onToggle} fixture={provider === 'fixture'} />
    <p data-testid="evidence-notice" className="text-xs leading-relaxed text-muted-foreground">{providerPresentation(provider).evidence} Model flags do not establish recorded failures or physical diagnoses.</p>
  </div>
}
