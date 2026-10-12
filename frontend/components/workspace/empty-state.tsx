import { ArrowUpRight } from 'lucide-react'
import { SUGGESTED_PROMPTS } from '@/lib/demo/engine'
import type { DemoCase } from '@/lib/demo/types'
import { StatusBadge } from './badges'

export function EmptyState({
  demoCase,
  onSend,
  disabled,
}: {
  demoCase: DemoCase
  onSend: (text: string) => void
  disabled: boolean
}) {
  return (
    <div className="mx-auto flex w-full max-w-xl flex-col items-start gap-8 py-10 sm:py-16">
      <div className="flex flex-col gap-3">
        <StatusBadge status={demoCase.status} />
        <h2 className="text-balance text-2xl font-semibold tracking-tight sm:text-[28px]">
          What would you like to know about this drive?
        </h2>
        <p className="text-pretty leading-relaxed text-muted-foreground">
          {demoCase.blurb} I can explain the measurements behind the score, find the procedure for its storage
          system, check records, and prepare a ticket draft for you to review.
        </p>
      </div>
      <ul className="grid w-full gap-2 sm:grid-cols-2">
        {SUGGESTED_PROMPTS.map((p) => (
          <li key={p}>
            <button
              type="button"
              disabled={disabled}
              onClick={() => onSend(p)}
              className="group flex h-full w-full items-start justify-between gap-3 rounded-xl border border-border bg-card px-4 py-3.5 text-left text-sm transition-colors hover:border-periwinkle/60 hover:bg-white disabled:opacity-50"
            >
              <span>{p}</span>
              <ArrowUpRight
                className="size-4 shrink-0 text-muted-foreground transition-colors group-hover:text-primary"
                aria-hidden="true"
              />
            </button>
          </li>
        ))}
      </ul>
      <p className="text-xs leading-relaxed text-muted-foreground">
        Responses in this prototype are prepared from the case’s historical telemetry, simulated records, and sample
        documentation. They are not live model output.
      </p>
    </div>
  )
}
