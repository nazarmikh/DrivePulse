'use client'

import { BookOpen, MessageSquare, MoreHorizontal, Plus } from 'lucide-react'
import Link from 'next/link'
import { Logo } from '@/components/brand/logo'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { cn } from '@/lib/utils'
import { useWorkspaceModes } from './workspace-modes'
import { historyKey } from '@/lib/chat/history'
import type { Conversation } from '@/lib/demo/types'

interface SidebarProps {
  conversations: Conversation[]
  activeId: string
  onSelectConversation: (id: string) => void
  onDeleteConversation: (id: string) => void
  onNew: () => void
}

export function Sidebar({
  conversations,
  activeId,
  onSelectConversation,
  onNew,
  onDeleteConversation,
}: SidebarProps) {
  const navigation = useWorkspaceModes()
  const shared = navigation?.historyEnabled ? navigation : null
  const recent = shared ? shared.history.map(c => ({ id: historyKey(c), title: c.title,
    updatedLabel: 'Saved locally · ' + (c.workspace === 'research' ? 'Research dataset' : 'Your HDD reports') })) :
    conversations.filter(c => c.persisted || c.messages.length > 0)
  const selectedId = shared ? shared.mode + ':' + (shared.activeChats[shared.mode] || '') : activeId
  const select = (id: string) => {
    const chat = shared?.history.find(c => historyKey(c) === id)
    if (chat) shared!.openChat(chat.workspace, chat.id)
    else onSelectConversation(id)
  }
  const remove = (id: string) => {
    const chat = shared?.history.find(c => historyKey(c) === id)
    if (chat) void shared!.deleteChat(chat)
    else onDeleteConversation(id)
  }

  return (
    <nav aria-label="Workspace" className="flex h-full flex-col bg-stone/60">
      <div className="flex items-center px-4 pt-4 pb-3">
        <Logo />
      </div>
      <div className="px-3">
        <button
          type="button"
          onClick={onNew}
          className="workspace-action flex w-full items-center gap-2 rounded-lg border border-border bg-card px-3 py-2 text-sm font-medium shadow-[0_1px_1px_rgba(48,55,68,0.04)] transition-colors hover:bg-white"
        >
          <Plus className="size-4" aria-hidden="true" />
          New chat
        </button>
      </div>

      {shared?.historyError && <p role="alert" className="px-4 pt-3 text-xs text-destructive">{shared.historyError} <button type="button" className="workspace-action rounded underline" onClick={() => void shared.refreshHistory()}>Retry loading chats</button></p>}
      <div className="scrollbar-thin mt-5 flex min-h-0 flex-1 flex-col gap-6 overflow-y-auto px-3 pb-4">
        <section className="flex flex-col gap-1">
          <h2 className="px-2 pb-1 text-[11px] font-medium tracking-wide text-muted-foreground uppercase">
            Recent
          </h2>
          {recent.length === 0 ? (
            <p className="px-2 text-sm text-muted-foreground">No conversations yet.</p>
          ) : (
            <ul className="flex flex-col gap-0.5">
              {recent.map((c) => (
                <li key={c.id} className="flex min-w-0 items-center">
                  <button
                    type="button"
                    onClick={() => select(c.id)}
                    aria-current={c.id === selectedId ? 'page' : undefined}
                    className={cn(
                      'workspace-action flex min-w-0 flex-1 items-start gap-2.5 rounded-lg px-2 py-1.5 text-left text-sm transition-colors',
                      c.id === selectedId ? 'bg-card text-foreground shadow-[0_1px_2px_rgba(48,55,68,0.06)]' : 'text-foreground/80 hover:bg-card/70',
                    )}
                  >
                    <MessageSquare className="mt-0.5 size-3.5 shrink-0 text-muted-foreground" aria-hidden="true" />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate">{c.title}</span>
                      <span className="block text-xs text-muted-foreground">
                        {c.updatedLabel}
                        {c.id.startsWith('sample-') && ' · Sample'}
                      </span>
                    </span>
                  </button>
                  <DropdownMenu><DropdownMenuTrigger aria-label={`Chat actions: ${c.title}`} className="workspace-action shrink-0 rounded p-2 hover:bg-card"><MoreHorizontal className="size-4" aria-hidden="true" /></DropdownMenuTrigger><DropdownMenuContent align="end"><DropdownMenuItem className="workspace-action" onClick={() => remove(c.id)}>Delete</DropdownMenuItem></DropdownMenuContent></DropdownMenu>
                </li>
              ))}
            </ul>
          )}
        </section>


      </div>

      <div className="flex flex-col gap-1 border-t border-border px-3 py-3">
        <Link
          href="/docs"
          className="flex items-center gap-2.5 rounded-lg px-2 py-1.5 text-sm text-foreground/80 transition-colors hover:bg-card/70"
        >
          <BookOpen className="size-4 text-muted-foreground" aria-hidden="true" />
          Documentation
        </Link>
      </div>
    </nav>
  )
}
