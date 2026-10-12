'use client'

import { PanelRightClose } from 'lucide-react'
import { useRef } from 'react'
import { cn } from '@/lib/utils'
import type { DemoCase, TicketDraft } from '@/lib/demo/types'
import { PanelEvidence } from './panel-evidence'
import { PanelOverview } from './panel-overview'
import { PanelTicket } from './panel-ticket'

export type PanelTab = 'overview' | 'evidence' | 'ticket'

const TABS: { id: PanelTab; label: string }[] = [
  { id: 'overview', label: 'Overview' },
  { id: 'evidence', label: 'Evidence' },
  { id: 'ticket', label: 'Ticket' },
]

interface ContextPanelProps {
  demoCase: DemoCase
  tab: PanelTab
  onTab: (t: PanelTab) => void
  sourceIds: string[]
  highlighted: string | null
  ticket: TicketDraft | null
  onTicketChange: (t: TicketDraft) => void
  onPrepareTicket: () => void
  busy: boolean
  limited: boolean
  onClose?: () => void
}

export function ContextPanel(props: ContextPanelProps) {
  const { demoCase, tab, onTab, onClose, ticket } = props
  const tabRefs = useRef<Record<PanelTab, HTMLButtonElement | null>>({ overview: null, evidence: null, ticket: null })

  function onKeyDown(e: React.KeyboardEvent) {
    const idx = TABS.findIndex((t) => t.id === tab)
    const next =
      e.key === 'ArrowRight' ? (idx + 1) % TABS.length : e.key === 'ArrowLeft' ? (idx - 1 + TABS.length) % TABS.length : -1
    if (next < 0) return
    e.preventDefault()
    onTab(TABS[next].id)
    tabRefs.current[TABS[next].id]?.focus()
  }

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex items-center justify-between gap-2 border-b border-border px-5 pt-3">
        <div role="tablist" aria-label="Case context" className="-mb-px flex gap-5" onKeyDown={onKeyDown}>
          {TABS.map((t) => (
            <button
              key={t.id}
              ref={(el) => {
                tabRefs.current[t.id] = el
              }}
              type="button"
              role="tab"
              id={`tab-${t.id}`}
              aria-selected={tab === t.id}
              aria-controls={`tabpanel-${t.id}`}
              tabIndex={tab === t.id ? 0 : -1}
              onClick={() => onTab(t.id)}
              className={cn(
                'relative flex items-center gap-1.5 border-b-2 pt-1.5 pb-2.5 text-sm transition-colors',
                tab === t.id
                  ? 'border-primary font-medium text-foreground'
                  : 'border-transparent text-muted-foreground hover:text-foreground',
              )}
            >
              {t.label}
              {t.id === 'ticket' && ticket && (
                <span className="size-1.5 rounded-full bg-periwinkle" aria-label="(draft available)" />
              )}
            </button>
          ))}
        </div>
        {onClose && (
          <button
            type="button"
            onClick={onClose}
            aria-label="Close context panel"
            className="mb-2 hidden rounded-md p-1.5 text-muted-foreground transition-colors hover:bg-stone hover:text-foreground lg:block"
          >
            <PanelRightClose className="size-4" aria-hidden="true" />
          </button>
        )}
      </div>
      <div
        role="tabpanel"
        id={`tabpanel-${tab}`}
        aria-labelledby={`tab-${tab}`}
        className="scrollbar-thin min-h-0 flex-1 overflow-y-auto px-5 pt-5 pb-0"
      >
        <div className={cn(tab !== 'ticket' && 'pb-8')}>
          {tab === 'overview' && <PanelOverview key={demoCase.id} demoCase={demoCase} />}
          {tab === 'evidence' && (
            <PanelEvidence demoCase={demoCase} sourceIds={props.sourceIds} highlighted={props.highlighted} />
          )}
          {tab === 'ticket' && (
            <div className={cn(!ticket && 'pb-8')}>
              <PanelTicket
                demoCase={demoCase}
                ticket={ticket}
                onChange={props.onTicketChange}
                onPrepare={props.onPrepareTicket}
                busy={props.busy}
                limited={props.limited}
              />
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
