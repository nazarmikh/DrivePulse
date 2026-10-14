
'use client'
import { useEffect, useRef } from 'react'
import { LogoMark } from '@/components/brand/logo'
import type { Message, SourceReference } from '@/lib/demo/types'
export function MessageList({ messages, onCite }: { messages: Message[]; onCite: (source: SourceReference) => void }) {
  const end = useRef<HTMLLIElement>(null)
  const last = messages.at(-1)
  useEffect(() => { end.current?.scrollIntoView({ block: 'end' }) }, [last?.id, last?.status])
  return <ol className="flex flex-col gap-8" aria-label="Conversation">{messages.map(m => <li key={m.id} className={m.role === 'user' ? 'flex justify-end' : 'flex gap-3 sm:gap-4'}>
    {m.role === 'assistant' && <LogoMark className="mt-0.5 size-7 shrink-0" />}
    <div className={m.role === 'user' ? 'max-w-[85%] rounded-2xl rounded-br-md bg-secondary px-4 py-2.5 text-secondary-foreground' : 'min-w-0 flex-1 text-[15px]'}>
      <span className="sr-only">{m.role === 'user' ? 'You:' : 'DrivePulse demo assistant:'}</span>
      <p className="whitespace-pre-wrap break-words leading-relaxed" role={m.status === 'error' ? 'alert' : undefined}>{m.text}</p>
      <p className="mt-2 text-xs text-muted-foreground" aria-label="Message context">{m.context.length ? m.context.map(c => `${c.serial} · ${c.predictionDate}`).join('; ') : 'General question · no drives attached'}</p>
      {m.status === 'loading' && <span role="status" className="sr-only">Preparing demo response</span>}
      {m.sources.length > 0 && <div className="mt-3 flex flex-wrap gap-2 text-xs text-muted-foreground">Sources: {m.sources.map(s => <button type="button" key={s.id} onClick={() => onCite(s)} className="text-left underline underline-offset-2 hover:text-foreground">{s.title}</button>)}</div>}
    </div>
  </li>)}<li ref={end} aria-hidden="true" /></ol>
}
