'use client'

import { ArrowUp, Square } from 'lucide-react'

import { useRef, useState } from 'react'
import { cn } from '@/lib/utils'
import { providerPresentation, type ProviderMode } from '@/lib/chat/presentation'

interface ComposerProps {
  value: string
  onChange: (value: string) => void
  provider?: ProviderMode
  onSend: (text: string) => void
  onStop?: () => Promise<void>
  busy: boolean
}

export function Composer({ onSend, busy, value, onChange, onStop, provider = 'fixture' }: ComposerProps) {
  const fixture = provider === 'fixture'
  const [stopping, setStopping] = useState(false)
  const stopIntent = useRef(false)
  const disabled = busy
  const canSend = value.trim().length > 0 && !disabled

  function submit() {
    if (!canSend) return
    onSend(value.trim())
  }

  async function stop() { if (!onStop || stopping) return; setStopping(true); try { await onStop() } finally { setStopping(false) } }

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault()
        submit()
      }}
      className="rounded-2xl border border-border bg-card shadow-[0_1px_2px_rgba(48,55,68,0.04),0_8px_24px_-12px_rgba(48,55,68,0.12)] transition-colors focus-within:border-periwinkle/60"
    >
      <label htmlFor="composer" className="sr-only">
        Ask a general question or about selected drives
      </label>
      <textarea
        id="composer"
        rows={1}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && !e.shiftKey) {
            if (e.nativeEvent.isComposing || e.keyCode === 229) return
            e.preventDefault()
            submit()
          }
        }}
        placeholder="Ask a question..."
        className="field-sizing-content block max-h-40 min-h-12 w-full resize-none bg-transparent px-4 pt-3.5 pb-1 text-[15px] leading-relaxed outline-none placeholder:text-muted-foreground"
      />
      <div className="flex items-center justify-between gap-3 px-3 pb-2.5">
        <span data-testid="composer-provider" className="pl-1 text-xs text-muted-foreground">
          {providerPresentation(provider).composer}
        </span>
        <button
          key={onStop ? 'stop' : 'send'}
          type="button"
          onPointerDown={() => { stopIntent.current = Boolean(onStop) }}
          onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); stopIntent.current = Boolean(onStop) } }}
          onKeyUp={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); if (onStop) void stop(); else if (!stopIntent.current) submit(); stopIntent.current = false } }}
          onClick={e => { if (e.detail > 1) return; if (onStop) void stop(); else if (!stopIntent.current) submit(); stopIntent.current = false }}
          disabled={onStop ? stopping : !canSend}
          aria-label={onStop ? 'Stop response' : busy && !fixture ? 'Submitting message' : 'Send message'}
          className={cn(
            'flex size-8 items-center justify-center rounded-lg transition-colors',
            (canSend || onStop) ? 'bg-primary text-primary-foreground hover:bg-[#4b5390]' : 'bg-stone text-muted-foreground',
          )}
        >
          {onStop ? <Square className="size-3.5" aria-hidden="true" /> : <ArrowUp className="size-4" aria-hidden="true" />}
        </button>
      </div>
    </form>
  )
}
