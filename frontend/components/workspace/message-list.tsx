'use client'

import { useEffect, useRef } from 'react'
import { LogoMark } from '@/components/brand/logo'
import { getSource } from '@/lib/demo/sources'
import type { DemoCase, Message } from '@/lib/demo/types'
import { ActivityLog } from './activity-log'
import { type BlockHandlers, MessageBlock } from './message-blocks'
import { Citation } from './rich-text'

interface MessageListProps {
  messages: Message[]
  demoCase: DemoCase
  busy: boolean
  onCite: (id: string) => void
  onSend: (text: string) => void
  onRetry: (messageId: string, text: string) => void
  onOpenTicket: () => void
}

export function MessageList({ messages, demoCase, busy, onCite, onSend, onRetry, onOpenTicket }: MessageListProps) {
  const endRef = useRef<HTMLLIElement>(null)
  const last = messages[messages.length - 1]
  const lastKey = last ? `${last.id}-${last.role === 'assistant' ? `${last.activityDone}-${last.status}` : ''}` : ''

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [lastKey])

  return (
    <ol className="flex flex-col gap-8" aria-label="Conversation">
      {messages.map((m, idx) => {
        if (m.role === 'user') {
          return (
            <li key={m.id} className="flex justify-end">
              <p className="max-w-[85%] rounded-2xl rounded-br-md bg-secondary px-4 py-2.5 leading-relaxed text-secondary-foreground">
                {m.text}
              </p>
            </li>
          )
        }

        const isLast = idx === messages.length - 1
        const h: BlockHandlers = {
          sources: m.sources,
          sourceTitle: (id) => getSource(id, demoCase).title,
          onCite,
          onSend,
          onRetry: (text) => onRetry(m.id, text),
          onOpenTicket,
          disabled: busy,
        }

        return (
          <li key={m.id} className="flex gap-3 sm:gap-4">
            <LogoMark className="mt-0.5 size-7 shrink-0" />
            <div className="flex min-w-0 flex-1 flex-col gap-3.5 text-[15px]">
              <span className="sr-only">DrivePulse assistant:</span>
              <ActivityLog message={m} />
              {m.blocks
                .filter((b) => b.type !== 'suggestions' || (isLast && !busy))
                .map((b, i) => (
                  <MessageBlock key={i} block={b} h={h} />
                ))}
              {m.status === 'done' && m.sources.length > 0 && (
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 pt-1 text-xs text-muted-foreground">
                  <span className="font-medium">Sources</span>
                  {m.sources.map((id, i) => {
                    const s = getSource(id, demoCase)
                    return (
                      <span key={id} className="inline-flex items-center gap-1">
                        <Citation index={i + 1} label={s.title} onClick={() => onCite(id)} />
                        <button type="button" onClick={() => onCite(id)} className="max-w-48 truncate hover:text-foreground hover:underline">
                          {s.title}
                        </button>
                      </span>
                    )
                  })}
                </div>
              )}
            </div>
          </li>
        )
      })}
      <li ref={endRef} aria-hidden="true" className="h-0" />
    </ol>
  )
}
