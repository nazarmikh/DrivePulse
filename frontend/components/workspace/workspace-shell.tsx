'use client'

import { useCallback, useEffect, useRef, useState } from 'react'
import { listHistory, deleteHistoryChat, sortHistory, type HistoryChat } from '@/lib/chat/history'
import { UploadedWorkspace } from '@/components/uploads/uploaded-workspace'
import { WorkspaceApp } from './workspace-app'
import { WorkspaceModeContext, workspaceUrl, type ModeNavigation, type WorkspaceMode } from './workspace-modes'

const locationMode = (): WorkspaceMode => new URLSearchParams(window.location.search).get('mode') === 'uploads' ? 'uploads' : 'research'

export function WorkspaceShell() {
  const historyEnabled = process.env.NEXT_PUBLIC_DRIVEPULSE_FIXTURES !== '1'
  const [history, setHistory] = useState<HistoryChat[]>([])
  const [historyError, setHistoryError] = useState('')
  const [activeChats, setActiveChats] = useState<ModeNavigation['activeChats']>({})
  const historyVersion = useRef(0)
  const refreshHistory = useCallback(async () => {
    if (!historyEnabled) return
    const version = ++historyVersion.current
    const modes = ['research', 'uploads'] as const
    const results = await Promise.allSettled(modes.map(listHistory))
    if (version !== historyVersion.current) return
    setHistory(old => sortHistory(modes.flatMap((owner, index) => {
      const result = results[index]
      return result.status === 'fulfilled' ? result.value : old.filter(chat => chat.workspace === owner)
    })))
    setHistoryError(results.flatMap((result, index) => result.status === 'rejected' ?
      [(modes[index] === 'research' ? 'Research' : 'Uploaded') + ' chats could not be loaded.'] : []).join(' '))
  }, [historyEnabled])
  useEffect(() => { void refreshHistory(); return () => { ++historyVersion.current } }, [refreshHistory])
  const titlePending = history.some(chat => chat.title_pending)
  useEffect(() => {
    if (!titlePending) return
    const timer = setInterval(() => { void refreshHistory() }, 3000)
    return () => clearInterval(timer)
  }, [titlePending, refreshHistory])
  const [mode, setMode] = useState<WorkspaceMode | null>(null)
  const [visited, setVisited] = useState<WorkspaceMode[]>([])
  const [restore, setRestore] = useState<ModeNavigation['restore']>(null)
  const current = useRef<WorkspaceMode | null>(null)
  const chatIds = useRef<Partial<Record<WorkspaceMode, string | null>>>({})
  const initialChats = useRef<Partial<Record<WorkspaceMode, string | null>>>({})
  const revision = useRef(0)
  const started = useRef<Partial<Record<WorkspaceMode, boolean>>>({})
  const markStarted = useCallback((owner: WorkspaceMode, value: boolean) => { started.current[owner] = value }, [])

  const activate = useCallback((next: WorkspaceMode, chat: string | null) => {
    current.current = next
    chatIds.current[next] = chat
    setActiveChats(old => ({ ...old, [next]: chat }))
    if (!(next in initialChats.current)) initialChats.current[next] = chat
    setVisited(old => old.includes(next) ? old : [...old, next])
    setMode(next)
  }, [])

  useEffect(() => {
    activate(locationMode(), new URLSearchParams(window.location.search).get('chat'))
    const back = () => {
      const next = locationMode(), chat = new URLSearchParams(window.location.search).get('chat')
      activate(next, chat)
      setRestore({ mode: next, chat, revision: ++revision.current })
    }
    window.addEventListener('popstate', back)
    return () => window.removeEventListener('popstate', back)
  }, [activate])

  const select = useCallback((next: WorkspaceMode) => {
    if (current.current === next) return
    const reset = Boolean(started.current[next])
    const chat = reset ? null : chatIds.current[next] ?? null
    window.history.pushState(null, '', workspaceUrl(next, chat))
    activate(next, chat)
    if (reset) setRestore({ mode: next, chat: null, reset: true, revision: ++revision.current })
  }, [activate])

  const openChat = useCallback((next: WorkspaceMode, id: string) => {
    if (current.current === next) window.history.replaceState(null, '', workspaceUrl(next, id))
    else window.history.pushState(null, '', workspaceUrl(next, id))
    activate(next, id)
    setRestore({ mode: next, chat: id, revision: ++revision.current })
  }, [activate])

  const deleteChat = useCallback(async (chat: HistoryChat) => {
    try {
      await deleteHistoryChat(chat)
      ++historyVersion.current // Invalidate lists fetched before this deletion.
      setHistory(old => old.filter(c => c.workspace !== chat.workspace || c.id !== chat.id))
      if (chatIds.current[chat.workspace] === chat.id) {
        chatIds.current[chat.workspace] = null
        setActiveChats(old => ({ ...old, [chat.workspace]: null }))
        if (current.current === chat.workspace) window.history.replaceState(null, '', workspaceUrl(chat.workspace))
        setRestore({ mode: chat.workspace, chat: null, revision: ++revision.current })
      }
      setHistoryError('')
    } catch (error) { setHistoryError('Could not delete chat: ' + (error as Error).message) }
  }, [])

  const rememberChat = useCallback((owner: WorkspaceMode, id: string | null) => {
    chatIds.current[owner] = id
    setActiveChats(old => ({ ...old, [owner]: id }))
    void refreshHistory()
    // A response submitted before a mode switch may finish in the background.
    if (current.current === owner) window.history.replaceState(null, '', workspaceUrl(owner, id))
  }, [refreshHistory])

  useEffect(() => {
    if (!mode) return
    // The previously focused switch becomes hidden; keep keyboard focus usable.
    document.querySelector<HTMLElement>(`[data-workspace-mode-panel="${mode}"] [aria-label="Workspace mode"] [aria-pressed="true"]`)?.focus({ preventScroll: true })
  }, [mode])

  if (!mode) return <p role="status" className="p-4 text-sm text-muted-foreground">Opening workspace…</p>
  return <WorkspaceModeContext.Provider value={{ mode, initialChats: initialChats.current, restore, select, rememberChat, historyEnabled, history, historyError, activeChats, refreshHistory, openChat, deleteChat, markStarted }}>
    {visited.map(value => <div key={value} data-workspace-mode-panel={value} hidden={value !== mode}>
      {value === 'research' ? <WorkspaceApp /> : <UploadedWorkspace />}
    </div>)}
  </WorkspaceModeContext.Provider>
}
