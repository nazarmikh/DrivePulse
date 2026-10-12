'use client'

import { Check, ChevronDown, LoaderCircle, X } from 'lucide-react'
import { useState } from 'react'
import { cn } from '@/lib/utils'
import type { AssistantMessage } from '@/lib/demo/types'

export function ActivityLog({ message }: { message: AssistantMessage }) {
  const [open, setOpen] = useState(false)
  const { activity, activityDone, status } = message
  if (activity.length === 0) return null

  const running = status === 'running'
  const current = activity[Math.min(activityDone, activity.length - 1)]

  if (running) {
    return (
      <div className="flex flex-col gap-1.5" aria-live="polite">
        {activity.slice(0, activityDone + 1).map((step, i) => {
          const done = i < activityDone
          return (
            <div key={step.tool + i} className="flex items-center gap-2 text-sm">
              {done ? (
                <Check className="size-3.5 text-ok" aria-hidden="true" />
              ) : (
                <LoaderCircle className="size-3.5 animate-spin text-primary" aria-hidden="true" />
              )}
              <span className={cn(done ? 'text-muted-foreground' : 'text-foreground')}>{step.label}</span>
              {done && <span className="font-mono text-[11px] text-muted-foreground">{step.detail}</span>}
            </div>
          )
        })}
        {activityDone >= activity.length && (
          <div className="flex items-center gap-2 text-sm text-foreground">
            <LoaderCircle className="size-3.5 animate-spin text-primary" aria-hidden="true" />
            Writing the answer
          </div>
        )}
        <span className="sr-only">{current.label}</span>
      </div>
    )
  }

  const failed = status === 'failed'
  const totalRecords = activity.slice(0, activityDone).length

  return (
    <div className="rounded-lg border border-border/80 bg-background/60">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-xs text-muted-foreground transition-colors hover:text-foreground"
      >
        {failed ? (
          <X className="size-3.5 text-danger" aria-hidden="true" />
        ) : (
          <Check className="size-3.5 text-ok" aria-hidden="true" />
        )}
        <span>
          {failed ? 'Stopped after' : 'Used'} {totalRecords} tool{totalRecords === 1 ? '' : 's'}
        </span>
        <span aria-hidden="true">·</span>
        <span>View activity</span>
        <ChevronDown className={cn('ml-auto size-3.5 transition-transform', open && 'rotate-180')} aria-hidden="true" />
      </button>
      {open && (
        <ol className="flex flex-col gap-2 border-t border-border/80 px-3 py-2.5">
          {activity.map((step, i) => (
            <li key={step.tool + i} className="grid grid-cols-[auto_1fr] items-start gap-x-2 text-xs">
              {i < activityDone ? (
                <Check className="mt-0.5 size-3 text-ok" aria-hidden="true" />
              ) : (
                <X className="mt-0.5 size-3 text-danger" aria-hidden="true" />
              )}
              <div className="flex flex-col gap-0.5">
                <span className="text-foreground">{step.label}</span>
                <span className="font-mono text-[11px] text-muted-foreground">
                  {step.tool}() → {i < activityDone ? step.detail : 'no response'}
                </span>
              </div>
            </li>
          ))}
        </ol>
      )}
    </div>
  )
}
