import type { DemoDrive, DriveContext } from '@/lib/demo/types'
import { providerPresentation, type ProviderMode } from '@/lib/chat/presentation'
import { DrivePicker } from './drive-picker'

export function EmptyState({ drives, selected, onToggle, provider = 'fixture', loading = false, error = '' }: {
  drives: readonly DemoDrive[]; selected: DriveContext[]; onToggle: (drive: DemoDrive) => void
  provider?: ProviderMode; loading?: boolean; error?: string
}) {
  return <div data-testid="research-empty" className="mx-auto flex w-full max-w-xl flex-col gap-4 sm:gap-5">
    <div className="flex flex-col gap-2">
      <h2 className="text-balance text-2xl font-semibold tracking-tight sm:text-[28px]">What would you like to investigate?</h2>
      <p className="text-[15px] leading-relaxed text-muted-foreground [@media(max-height:500px)]:hidden [@container(max-height:240px)]:hidden">Ask a question, or select demo drives below to add context.</p>
    </div>
    {loading && <p role="status" className="text-sm text-muted-foreground">Loading model-flagged drives…</p>}
    {error && <p role="alert" className="text-sm text-destructive">Flagged cards unavailable: {error}. General questions remain available.</p>}
    <div className="[@media(max-height:700px)]:hidden max-sm:[@media(max-height:760px)]:hidden [@container(max-height:350px)]:hidden max-sm:[@container(max-height:480px)]:hidden"><DrivePicker drives={drives} selected={selected} onToggle={onToggle} fixture={provider === 'fixture'} compact /></div>
    <p data-testid="evidence-notice" className="text-xs leading-relaxed text-muted-foreground [@media(max-height:500px)]:hidden [@container(max-height:240px)]:hidden">{providerPresentation(provider).evidence} Model flags do not establish recorded failures or physical diagnoses.</p>
  </div>
}
