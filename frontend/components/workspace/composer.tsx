'use client'

import { ArrowUp, Gauge } from 'lucide-react'
import { useState } from 'react'
import { cn } from '@/lib/utils'

interface ComposerProps {
  onSend: (text: string) => void
  busy: boolean
  used: number
  limit: number
}

export function Composer({ onSend, busy, used, limit }: ComposerProps) {
  const [value, setValue] = useState('')
  const limited = used >= limit
  const disabled = busy || limited
  const canSend = value.trim().length > 0 && !disabled

  function submit() {
    if (!canSend) return
    onSend(value.trim())
    setValue('')
  }

  if (limited) {
    return (
      <div role="status" className="flex items-start gap-3 rounded-2xl border border-[#ead9b4] bg-warning-soft px-4 py-3.5">
        <Gauge className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden="true" />
        <div className="text-sm">
          <p className="font-medium text-warning">Daily demo limit reached</p>
          <p className="mt-0.5 text-foreground">
            {`You've used all ${limit} prompts for today. Saved conversations and ticket drafts stay available to read, copy, and export.`}
          </p>
        </div>
      </div>
    )
  }

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault()
        submit()
      }}
      className="rounded-2xl border border-border bg-card shadow-[0_1px_2px_rgba(48,55,68,0.04),0_8px_24px_-12px_rgba(48,55,68,0.12)] transition-colors focus-within:border-periwinkle/60"
    >
      <label htmlFor="composer" className="sr-only">
        Ask about this drive
      </label>
      <textarea
        id="composer"
        rows={1}
        value={value}
        onChange={(e) => setValue(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && !e.shiftKey) {
            if (e.nativeEvent.isComposing || e.keyCode === 229) return
            e.preventDefault()
            submit()
          }
        }}
        placeholder="Ask about this drive, its procedure, or the ticket…"
        className="field-sizing-content block max-h-40 min-h-12 w-full resize-none bg-transparent px-4 pt-3.5 pb-1 text-[15px] leading-relaxed outline-none placeholder:text-muted-foreground"
      />
      <div className="flex items-center justify-between gap-3 px-3 pb-2.5">
        <span className="pl-1 text-xs text-muted-foreground">
          {`Prepared responses · ${used} of ${limit} demo prompts used`}
        </span>
        <button
          type="submit"
          disabled={!canSend}
          aria-label="Send message"
          className={cn(
            'flex size-8 items-center justify-center rounded-lg transition-colors',
            canSend ? 'bg-primary text-primary-foreground hover:bg-[#4b5390]' : 'bg-stone text-muted-foreground',
          )}
        >
          <ArrowUp className="size-4" aria-hidden="true" />
        </button>
      </div>
    </form>
  )
}
