import type { RefObject } from 'react'
import { Menu } from 'lucide-react'

export function ChatHeader({ title, subtitle = 'Historical data · 15 May 2026', onOpenSidebar, onChooseDrives, chooseButtonRef, ready = true }: {
  ready?: boolean; title: string; subtitle?: string; onOpenSidebar: () => void
  onChooseDrives?: () => void; chooseButtonRef?: RefObject<HTMLButtonElement | null>
}) {
  return <header className="flex min-h-16 shrink-0 items-center gap-3 border-b border-border bg-background/90 px-4 py-3 backdrop-blur sm:px-6">
    <button type="button" onClick={onOpenSidebar} aria-label="Open navigation" className="workspace-action -ml-1 rounded-md p-1.5 text-muted-foreground hover:bg-stone lg:hidden"><Menu className="size-5" aria-hidden="true" /></button>
    <div className="min-w-0 flex-1"><h1 className="truncate text-[15px] font-semibold">{title}</h1><p className="truncate text-xs text-muted-foreground" title={subtitle}>{subtitle}</p></div>
    {onChooseDrives && <button disabled={!ready} ref={chooseButtonRef} type="button" onClick={onChooseDrives} aria-haspopup="dialog" className="workspace-action shrink-0 rounded-lg border border-border bg-card px-2.5 py-1.5 text-sm hover:bg-white">Choose drives</button>}
  </header>
}
