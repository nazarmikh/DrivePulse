'use client'

import { Check, Copy, Download, FileText } from 'lucide-react'
import { useState } from 'react'
import { ticketToMarkdown } from '@/lib/demo/engine'
import { getSource } from '@/lib/demo/sources'
import type { DemoCase, TicketDraft } from '@/lib/demo/types'

const FIELDS: { key: keyof Omit<TicketDraft, 'sources' | 'updatedAt' | 'title' | 'priority'>; label: string }[] = [
  { key: 'asset', label: 'Asset details' },
  { key: 'evidence', label: 'Observed evidence' },
  { key: 'procedure', label: 'Relevant procedure' },
  { key: 'prerequisites', label: 'Prerequisites' },
  { key: 'missing', label: 'Missing information' },
]

const inputClass =
  'w-full rounded-lg border border-border bg-card px-3 py-2 text-sm leading-relaxed outline-none transition-colors focus:border-periwinkle focus:ring-3 focus:ring-periwinkle/15'

export function PanelTicket({
  demoCase,
  ticket,
  onChange,
  onPrepare,
  busy,
  limited,
}: {
  demoCase: DemoCase
  ticket: TicketDraft | null
  onChange: (t: TicketDraft) => void
  onPrepare: () => void
  busy: boolean
  limited: boolean
}) {
  const [copied, setCopied] = useState(false)

  if (!ticket) {
    return (
      <div className="flex flex-col items-start gap-4 rounded-xl border border-dashed border-border bg-card/60 p-6">
        <span className="flex size-10 items-center justify-center rounded-lg bg-mist">
          <FileText className="size-5 text-primary" aria-hidden="true" />
        </span>
        <div>
          <p className="font-medium">No ticket draft yet</p>
          <p className="mt-1 text-sm leading-relaxed text-muted-foreground">
            Ask the assistant to prepare one. It will fill in what the records support and list anything it
            couldn’t confirm.
          </p>
        </div>
        <button
          type="button"
          onClick={onPrepare}
          disabled={busy || limited}
          className="rounded-lg bg-primary px-3.5 py-2 text-sm font-medium text-primary-foreground transition-colors hover:bg-[#4b5390] disabled:opacity-50"
        >
          Prepare a ticket draft
        </button>
      </div>
    )
  }

  const set = (patch: Partial<TicketDraft>) => onChange({ ...ticket, ...patch, updatedAt: new Date().toISOString() })
  const md = () => ticketToMarkdown(ticket, demoCase)

  async function copy() {
    try {
      await navigator.clipboard.writeText(md())
      setCopied(true)
      setTimeout(() => setCopied(false), 1800)
    } catch {
      setCopied(false)
    }
  }

  function exportDraft() {
    const blob = new Blob([md()], { type: 'text/markdown' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `drivepulse-ticket-${demoCase.serial}.md`
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div className="flex flex-col gap-5">
      <div className="rounded-xl border border-[#ead9b4] bg-warning-soft px-3.5 py-2.5 text-sm">
        <p className="font-medium text-warning">Draft — requires review</p>
        <p className="mt-0.5 text-[13px] leading-relaxed text-foreground">
          Not submitted anywhere. Check each field against the sources before using it.
        </p>
      </div>

      <div className="flex flex-col gap-1.5">
        <label htmlFor="t-title" className="text-xs font-medium text-muted-foreground">
          Title
        </label>
        <input id="t-title" value={ticket.title} onChange={(e) => set({ title: e.target.value })} className={inputClass} />
      </div>
      <div className="flex flex-col gap-1.5">
        <label htmlFor="t-priority" className="text-xs font-medium text-muted-foreground">
          Priority
        </label>
        <input
          id="t-priority"
          value={ticket.priority}
          onChange={(e) => set({ priority: e.target.value })}
          className={inputClass}
        />
      </div>
      {FIELDS.map((f) => (
        <div key={f.key} className="flex flex-col gap-1.5">
          <label htmlFor={`t-${f.key}`} className="text-xs font-medium text-muted-foreground">
            {f.label}
          </label>
          <textarea
            id={`t-${f.key}`}
            value={ticket[f.key]}
            onChange={(e) => set({ [f.key]: e.target.value })}
            className={`${inputClass} field-sizing-content min-h-20 resize-none ${f.key === 'missing' ? 'border-[#ecc9c4] bg-danger-soft/40' : ''}`}
          />
        </div>
      ))}

      <div className="flex flex-col gap-2">
        <p className="text-xs font-medium text-muted-foreground">Sources</p>
        <ul className="flex flex-col gap-1">
          {ticket.sources.map((id, i) => {
            const s = getSource(id, demoCase)
            return (
              <li key={id} className="flex gap-2 text-[13px]">
                <span className="font-mono text-xs text-muted-foreground">{i + 1}</span>
                <span className="min-w-0 truncate">{s.title}</span>
              </li>
            )
          })}
        </ul>
      </div>

      <div className="sticky bottom-0 -mx-5 flex gap-2 border-t border-border bg-background/95 px-5 py-3 backdrop-blur">
        <button
          type="button"
          onClick={copy}
          className="inline-flex flex-1 items-center justify-center gap-2 rounded-lg bg-primary px-3 py-2 text-sm font-medium text-primary-foreground transition-colors hover:bg-[#4b5390]"
        >
          {copied ? <Check className="size-4" aria-hidden="true" /> : <Copy className="size-4" aria-hidden="true" />}
          {copied ? 'Copied' : 'Copy ticket'}
        </button>
        <button
          type="button"
          onClick={exportDraft}
          className="inline-flex flex-1 items-center justify-center gap-2 rounded-lg border border-border bg-card px-3 py-2 text-sm font-medium transition-colors hover:bg-white"
        >
          <Download className="size-4" aria-hidden="true" />
          Export draft
        </button>
        <span className="sr-only" aria-live="polite">
          {copied ? 'Ticket copied to clipboard' : ''}
        </span>
      </div>
    </div>
  )
}
