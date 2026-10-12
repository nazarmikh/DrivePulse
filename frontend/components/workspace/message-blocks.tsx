'use client'

import { AlertCircle, ArrowDownRight, ArrowRight, ArrowUpRight, CircleCheck, CircleDashed, FileText, RotateCcw, TriangleAlert } from 'lucide-react'
import { cn } from '@/lib/utils'
import type { Block } from '@/lib/demo/types'
import { RichText } from './rich-text'

export interface BlockHandlers {
  sources: string[]
  sourceTitle: (id: string) => string
  onCite: (id: string) => void
  onSend: (text: string) => void
  onRetry: (text: string) => void
  onOpenTicket: () => void
  disabled: boolean
}

export function MessageBlock({ block, h }: { block: Block; h: BlockHandlers }) {
  const rich = (text: string) => (
    <RichText text={text} sources={h.sources} sourceTitle={h.sourceTitle} onCite={h.onCite} />
  )

  switch (block.type) {
    case 'text':
      return <p className="text-pretty leading-relaxed">{rich(block.text)}</p>

    case 'list':
      return (
        <ul className="flex flex-col gap-1.5 pl-1">
          {block.items.map((item) => (
            <li key={item} className="flex gap-2.5 leading-relaxed">
              <span className="mt-[0.6em] size-1 shrink-0 rounded-full bg-periwinkle" aria-hidden="true" />
              <span>{rich(item)}</span>
            </li>
          ))}
        </ul>
      )

    case 'metrics':
      return (
        <div className="overflow-hidden rounded-xl border border-border bg-card">
          <div className="flex items-center justify-between gap-2 border-b border-border bg-stone/50 px-4 py-2">
            <span className="text-xs font-medium text-muted-foreground">{block.title}</span>
            <button
              type="button"
              onClick={() => h.onCite(block.sourceId)}
              className="font-mono text-[11px] text-primary hover:underline"
            >
              Source {h.sources.indexOf(block.sourceId) + 1}
            </button>
          </div>
          <table className="w-full text-sm">
            <caption className="sr-only">{block.title}</caption>
            <thead className="sr-only">
              <tr>
                <th>Attribute</th>
                <th>Window start</th>
                <th>Analysis date</th>
              </tr>
            </thead>
            <tbody>
              {block.rows.map((r) => {
                const Icon = r.trend === 'up' ? ArrowUpRight : r.trend === 'down' ? ArrowDownRight : ArrowRight
                return (
                  <tr key={r.label} className="border-b border-border/70 last:border-0">
                    <th scope="row" className="px-4 py-2.5 text-left font-normal text-foreground">
                      {r.label}
                    </th>
                    <td className="py-2.5 text-right font-mono text-muted-foreground tabular-nums">{r.from}</td>
                    <td className="w-8 py-2.5 text-center">
                      <Icon
                        className={cn('mx-auto size-3.5', r.trend === 'up' ? 'text-warning' : 'text-muted-foreground')}
                        aria-label={r.trend === 'up' ? 'rising' : r.trend === 'down' ? 'falling' : 'unchanged'}
                      />
                    </td>
                    <td className="py-2.5 pr-4 text-right font-mono font-medium tabular-nums">{r.to}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )

    case 'procedure':
      return (
        <div className="rounded-xl border border-border bg-card">
          <div className="flex items-start justify-between gap-3 border-b border-border px-4 py-3">
            <div className="flex items-start gap-2.5">
              <FileText className="mt-0.5 size-4 text-periwinkle" aria-hidden="true" />
              <div>
                <p className="text-sm font-medium">{block.title}</p>
                <p className="text-xs text-muted-foreground">{block.system} · Reference doc (sample)</p>
              </div>
            </div>
            <button
              type="button"
              onClick={() => h.onCite(block.sourceId)}
              className="shrink-0 font-mono text-[11px] text-primary hover:underline"
            >
              Source {h.sources.indexOf(block.sourceId) + 1}
            </button>
          </div>
          <ol className="flex flex-col gap-2 px-4 py-3">
            {block.steps.map((s, i) => (
              <li key={s} className="grid grid-cols-[1.25rem_1fr] gap-2 text-sm leading-relaxed">
                <span className="font-mono text-xs leading-6 text-muted-foreground">{i + 1}</span>
                <span>{s}</span>
              </li>
            ))}
          </ol>
        </div>
      )

    case 'checklist':
      return (
        <div className="rounded-xl border border-border bg-card">
          <p className="border-b border-border px-4 py-2 text-xs font-medium text-muted-foreground">{block.title}</p>
          <ul className="divide-y divide-border/70">
            {block.items.map((item) => (
              <li key={item.label} className="flex items-start gap-3 px-4 py-2.5 text-sm">
                {item.status === 'ok' ? (
                  <CircleCheck className="mt-0.5 size-4 shrink-0 text-ok" aria-label="Available" />
                ) : item.status === 'warn' ? (
                  <TriangleAlert className="mt-0.5 size-4 shrink-0 text-warning" aria-label="Needs attention" />
                ) : (
                  <CircleDashed className="mt-0.5 size-4 shrink-0 text-danger" aria-label="Missing" />
                )}
                <span className="min-w-0 flex-1">
                  <span className="block font-medium">{item.label}</span>
                  <span className="block text-muted-foreground">{item.detail}</span>
                </span>
              </li>
            ))}
          </ul>
        </div>
      )

    case 'question':
      return (
        <div className="rounded-xl border border-[#d6d0e6] bg-lavender/60 p-4">
          <p className="font-medium">{block.prompt}</p>
          {block.answered ? (
            <p className="mt-2 text-sm text-muted-foreground">
              Answered: <span className="text-foreground">{block.answered}</span>
            </p>
          ) : (
            <div className="mt-3 flex flex-wrap gap-2">
              {block.options.map((o) => (
                <button
                  key={o}
                  type="button"
                  disabled={h.disabled}
                  onClick={() => h.onSend(o)}
                  className="rounded-full border border-[#cfc6e2] bg-card px-3.5 py-1.5 text-sm transition-colors hover:border-periwinkle hover:bg-white disabled:opacity-50"
                >
                  {o}
                </button>
              ))}
            </div>
          )}
        </div>
      )

    case 'ticket-ready':
      return (
        <button
          type="button"
          onClick={h.onOpenTicket}
          className="group flex w-full items-center gap-3 rounded-xl border border-border bg-card px-4 py-3 text-left transition-colors hover:border-periwinkle/60"
        >
          <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-mist">
            <FileText className="size-4 text-primary" aria-hidden="true" />
          </span>
          <span className="min-w-0 flex-1">
            <span className="block text-xs font-medium text-warning">Draft — requires review</span>
            <span className="block truncate text-sm font-medium">{block.title}</span>
          </span>
          <span className="shrink-0 text-sm text-primary group-hover:underline">Open draft</span>
        </button>
      )

    case 'error':
      return (
        <div role="alert" className="flex items-start gap-3 rounded-xl border border-[#ecc9c4] bg-danger-soft px-4 py-3">
          <AlertCircle className="mt-0.5 size-4 shrink-0 text-danger" aria-hidden="true" />
          <div className="flex-1 text-sm">
            <p className="font-medium text-danger">Request failed</p>
            <p className="mt-0.5 text-foreground">{block.text}</p>
          </div>
          <button
            type="button"
            onClick={() => h.onRetry(block.retryPrompt)}
            disabled={h.disabled}
            className="inline-flex shrink-0 items-center gap-1.5 rounded-md border border-[#e3b9b3] bg-card px-2.5 py-1 text-sm font-medium text-danger transition-colors hover:bg-white disabled:opacity-50"
          >
            <RotateCcw className="size-3.5" aria-hidden="true" />
            Retry
          </button>
        </div>
      )

    case 'suggestions':
      return (
        <div className="flex flex-wrap gap-2 pt-1">
          {block.items.map((s) => (
            <button
              key={s}
              type="button"
              disabled={h.disabled}
              onClick={() => h.onSend(s)}
              className="rounded-full border border-border bg-card px-3 py-1 text-[13px] text-muted-foreground transition-colors hover:border-periwinkle/60 hover:text-foreground disabled:opacity-50"
            >
              {s}
            </button>
          ))}
        </div>
      )
  }
}
