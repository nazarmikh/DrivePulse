import { Menu, PanelRightOpen } from 'lucide-react'
import { formatDate } from '@/lib/demo/cases'
import type { DemoCase } from '@/lib/demo/types'
import { DataTag, StatusBadge } from './badges'

export function ChatHeader({
  demoCase: c,
  panelOpen,
  onOpenSidebar,
  onTogglePanel,
}: {
  demoCase: DemoCase
  panelOpen: boolean
  onOpenSidebar: () => void
  onTogglePanel: () => void
}) {
  return (
    <header className="flex items-center gap-3 border-b border-border bg-background/90 px-4 py-3 backdrop-blur sm:px-6">
      <button
        type="button"
        onClick={onOpenSidebar}
        aria-label="Open navigation"
        className="-ml-1 rounded-md p-1.5 text-muted-foreground transition-colors hover:bg-stone hover:text-foreground lg:hidden"
      >
        <Menu className="size-5" aria-hidden="true" />
      </button>
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <div className="flex min-w-0 items-center gap-2">
          <h1 className="truncate text-[15px] font-semibold">{c.label}</h1>
          <StatusBadge status={c.status} className="hidden sm:inline-flex" />
        </div>
        <p className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground">
          <span className="font-mono text-foreground/80">{c.serial}</span>
          <span aria-hidden="true">·</span>
          <span className="truncate">
            {c.vendor} {c.model}
          </span>
          <span aria-hidden="true">·</span>
          <span>
            Analysed <time dateTime={c.analysisDate}>{formatDate(c.analysisDate)}</time>
          </span>
          <DataTag kind="historical" className="ml-0.5" />
        </p>
      </div>
      <button
        type="button"
        onClick={onTogglePanel}
        aria-expanded={panelOpen}
        className={`inline-flex shrink-0 items-center gap-2 rounded-lg border border-border bg-card px-2.5 py-1.5 text-sm transition-colors hover:bg-white ${panelOpen ? 'lg:hidden' : ''}`}
      >
        <PanelRightOpen className="size-4 text-muted-foreground" aria-hidden="true" />
        <span className="hidden sm:inline">Context</span>
        <span className="sr-only sm:hidden">Open context panel</span>
      </button>
    </header>
  )
}
