
'use client'
import { useEffect, type RefObject } from 'react'
import { LogoMark } from '@/components/brand/logo'
import { AssistantMarkdown } from './assistant-markdown'
import type { Message, SourceReference } from '@/lib/demo/types'
const reasonLabel = (reason: string) => ({ spending_limit: 'Local test spending allowance exhausted', spend_call_active: 'Another project request is generating. Wait for it to finish, then retry.', spend_usage_unresolved: 'Previous API usage needs review. New paid calls are blocked to protect the spending allowance.', unpriced_model: 'This model is not covered by the local test allowance' }[reason] || reason)
export function MessageList({ messages, onCite, onRetry, scrollContainerRef }: { messages: Message[]; onCite: (source: SourceReference) => void; onRetry?: (id: string) => void; scrollContainerRef?: RefObject<HTMLDivElement | null> }) {
  const last = messages.at(-1)
  useEffect(() => {
    // Scroll only the message pane; scrollIntoView can also move its page ancestors.
    const viewport = scrollContainerRef?.current
    viewport?.scrollTo({ top: viewport.scrollHeight, behavior: 'instant' })
  }, [last?.id, last?.status, scrollContainerRef])
  return <ol className="flex flex-col gap-8" aria-label="Conversation">{messages.map(m => <li data-role={m.role} data-status={m.status} key={m.id} className={m.role === 'user' ? 'flex justify-end' : 'flex gap-3 sm:gap-4'}>
    {m.role === 'assistant' && <LogoMark className="mt-0.5 size-7 shrink-0" />}
    <div className={m.role === 'user' ? 'max-w-[85%] rounded-2xl rounded-br-md bg-secondary px-4 py-2.5 text-secondary-foreground' : 'min-w-0 flex-1 text-[15px]'}>
      <span className="sr-only">{m.role === 'user' ? 'You:' : 'DrivePulse assistant:'}</span>
      {m.role === 'assistant'
        ? <div role={m.status === 'error' ? 'alert' : undefined}><AssistantMarkdown text={m.text} /></div>
        : <p className="whitespace-pre-wrap break-words leading-relaxed">{m.text}</p>}
      <p className="mt-2 text-xs text-muted-foreground" aria-label="Message context">{m.context.length ? m.context.map(c => `${c.serial} · ${c.predictionDate}`).join('; ') : 'General question · no drives attached'}</p>
      {m.status === 'loading' && <p role="status" className="mt-2 text-xs text-muted-foreground">Preparing response</p>}
      {m.role === 'assistant' && m.status && !['done', 'loading'].includes(m.status) && <p role="status" className="mt-2 text-sm">{m.status === 'error' ? 'Response failed' : `Response ${m.status}`} · incomplete{m.reason ? ` (${reasonLabel(m.reason)})` : ''}</p>}
      {m.attemptNumber && <p className="text-xs text-muted-foreground">Attempt {m.attemptNumber}</p>}
      {onRetry && m === messages.at(-1) && m.status && !['done', 'loading'].includes(m.status) && <button type="button" className="workspace-action mt-2 rounded border px-3 py-1" onClick={() => onRetry(m.id)}>Retry response</button>}
      {m.sources.length > 0 && <div className="mt-3 flex flex-wrap gap-2 text-xs text-muted-foreground">Sources: {m.sources.map(s => <button type="button" key={s.id} onClick={() => onCite(s)} className="workspace-action text-left underline underline-offset-2 hover:text-foreground">{s.title}</button>)}</div>}
    </div>
  </li>)}</ol>
}
