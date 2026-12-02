'use client'

import { createContext, useContext, useEffect } from 'react'
import type { HistoryChat } from '@/lib/chat/history'

export type WorkspaceMode = 'research' | 'uploads'
export type ModeNavigation = {
  mode: WorkspaceMode
  initialChats: Partial<Record<WorkspaceMode, string | null>>
  restore: { mode: WorkspaceMode; chat: string | null; revision: number; reset?: boolean } | null
  historyEnabled: boolean
  history: HistoryChat[]
  historyError: string
  activeChats: Partial<Record<WorkspaceMode, string | null>>
  refreshHistory: () => Promise<void>
  openChat: (mode: WorkspaceMode, id: string) => void
  deleteChat: (chat: HistoryChat) => Promise<void>
  markStarted: (mode: WorkspaceMode, started: boolean) => void
  select: (mode: WorkspaceMode) => void
  rememberChat: (mode: WorkspaceMode, id: string | null) => void
}

export const WorkspaceModeContext = createContext<ModeNavigation | null>(null)
export const useWorkspaceModes = () => useContext(WorkspaceModeContext)

export function workspaceUrl(mode: WorkspaceMode, chat: string | null = null) {
  const query = new URLSearchParams()
  if (mode === 'uploads') query.set('mode', 'uploads')
  if (chat) query.set('chat', chat)
  return '/workspace' + (query.size ? '?' + query.toString() : '')
}

export function WorkspaceModeSwitch({ owner, hasMessages, ready, busy = false }: { owner: WorkspaceMode; hasMessages: boolean; ready: boolean; busy?: boolean }) {
  const navigation = useWorkspaceModes()
  const markStarted = navigation?.markStarted
  useEffect(() => { markStarted?.(owner, hasMessages) }, [markStarted, owner, hasMessages])
  if (!navigation || hasMessages || !ready) return null
  return <div className="flex shrink-0 justify-center border-b border-border px-4 py-2 sm:px-6">
    <div role="group" aria-label="Workspace mode" className="inline-flex max-w-full rounded-full bg-secondary p-1">
      {(['research', 'uploads'] as const).map(mode => <button
        key={mode} type="button" disabled={busy} aria-pressed={navigation.mode === mode}
        onClick={() => navigation.select(mode)}
        className={'workspace-action min-w-0 rounded-full border disabled:opacity-50 px-3 py-1.5 text-xs font-medium sm:px-5 sm:text-sm ' +
          (navigation.mode === mode ? 'border-border bg-card text-foreground shadow-sm' : 'border-transparent text-muted-foreground hover:text-foreground')}
      >{mode === 'research' ? 'Research dataset' : 'Your HDD reports'}</button>)}
    </div>
  </div>
}
