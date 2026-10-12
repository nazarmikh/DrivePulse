'use client'

import { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore } from 'react'
import { Sheet, SheetContent, SheetTitle } from '@/components/ui/sheet'
import { getCase } from '@/lib/demo/cases'
import { buildTicket, initialConversations, markQuestionAnswered, respond, uid } from '@/lib/demo/engine'
import type { AssistantMessage, Conversation, TicketDraft } from '@/lib/demo/types'
import { ChatHeader } from './chat-header'
import { Composer } from './composer'
import { ContextPanel, type PanelTab } from './context-panel'
import { EmptyState } from './empty-state'
import { MessageList } from './message-list'
import { Sidebar } from './sidebar'

const DAILY_LIMIT = 20
const STEP_MS = 700
const DEFAULT_SOURCES = ['tel', 'score', 'asset']
const FAILING_CASE = 'uncorrectable'

function useIsDesktop() {
  return useSyncExternalStore(
    (cb) => {
      const mq = window.matchMedia('(min-width: 1024px)')
      mq.addEventListener('change', cb)
      return () => mq.removeEventListener('change', cb)
    },
    () => window.matchMedia('(min-width: 1024px)').matches,
    () => true,
  )
}

function emptyConversation(caseId: string): Conversation {
  return {
    id: uid('c'),
    caseId,
    title: getCase(caseId).label,
    updatedLabel: 'Just now',
    messages: [],
    storageAnswer: null,
    ticket: null,
  }
}

export function WorkspaceApp() {
  const [conversations, setConversations] = useState<Conversation[]>(initialConversations)
  const [activeId, setActiveId] = useState(() => conversations[0].id)
  const [used, setUsed] = useState(0)
  const [busy, setBusy] = useState(false)
  const [tab, setTab] = useState<PanelTab>('overview')
  const [highlighted, setHighlighted] = useState<string | null>(null)
  const [panelOpen, setPanelOpen] = useState(true)
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const isDesktop = useIsDesktop()
  const timers = useRef<number[]>([])
  const failedOnce = useRef(new Set<string>())

  useEffect(() => () => timers.current.forEach((t) => window.clearTimeout(t)), [])

  const active = conversations.find((c) => c.id === activeId) ?? conversations[0]
  const demoCase = getCase(active.caseId)
  const limited = used >= DAILY_LIMIT

  const sourceIds = useMemo(() => {
    const ids = [...DEFAULT_SOURCES]
    for (const m of active.messages) {
      if (m.role === 'assistant') for (const s of m.sources) if (!ids.includes(s)) ids.push(s)
    }
    return ids
  }, [active.messages])

  const update = useCallback((id: string, fn: (c: Conversation) => Conversation) => {
    setConversations((prev) => prev.map((c) => (c.id === id ? fn(c) : c)))
  }, [])

  const updateAssistant = useCallback(
    (convoId: string, msgId: string, patch: Partial<AssistantMessage>) =>
      update(convoId, (c) => ({
        ...c,
        messages: c.messages.map((m) => (m.id === msgId && m.role === 'assistant' ? { ...m, ...patch } : m)),
      })),
    [update],
  )

  const send = useCallback(
    (text: string, base?: Conversation) => {
      if (busy || used >= DAILY_LIMIT) return
      const convo = base ?? active
      const result = respond(text, convo)
      const shouldFail = convo.caseId === FAILING_CASE && !failedOnce.current.has(convo.id)
      const msgId = uid('a')
      const prior = result.storageAnswer ? markQuestionAnswered(convo, text) : convo.messages
      const running: AssistantMessage = {
        id: msgId,
        role: 'assistant',
        status: 'running',
        activity: result.activity,
        activityDone: 0,
        blocks: [],
        sources: [],
      }

      setBusy(true)
      setUsed((u) => u + 1)
      update(convo.id, (c) => ({
        ...c,
        title: c.messages.length === 0 ? text.replace(/[.?]$/, '') + ` · ${getCase(c.caseId).serial}` : c.title,
        updatedLabel: 'Just now',
        messages: [...prior, { id: uid('u'), role: 'user', text }, running],
      }))

      const stopAt = shouldFail ? Math.min(2, result.activity.length) : result.activity.length
      for (let i = 1; i <= stopAt; i++) {
        timers.current.push(
          window.setTimeout(() => updateAssistant(convo.id, msgId, { activityDone: i }), STEP_MS * i),
        )
      }

      timers.current.push(
        window.setTimeout(
          () => {
            if (shouldFail) {
              failedOnce.current.add(convo.id)
              updateAssistant(convo.id, msgId, {
                status: 'failed',
                blocks: [
                  {
                    type: 'error',
                    text: 'The asset records service did not respond in time (simulated timeout). Nothing was saved, and no partial answer is shown.',
                    retryPrompt: text,
                  },
                ],
              })
            } else {
              update(convo.id, (c) => {
                const next: Conversation = {
                  ...c,
                  storageAnswer: result.storageAnswer ?? c.storageAnswer,
                  messages: c.messages.map((m) =>
                    m.id === msgId && m.role === 'assistant'
                      ? { ...m, status: 'done', blocks: result.blocks, sources: result.sources }
                      : m,
                  ),
                }
                return result.buildTicket ? { ...next, ticket: buildTicket(getCase(c.caseId), next) } : next
              })
            }
            setBusy(false)
          },
          STEP_MS * (stopAt + 1),
        ),
      )
    },
    [active, busy, used, update, updateAssistant],
  )

  const retry = useCallback(
    (messageId: string, text: string) => {
      const idx = active.messages.findIndex((m) => m.id === messageId)
      if (idx < 1) return
      const trimmed = { ...active, messages: active.messages.slice(0, idx - 1) }
      update(active.id, () => trimmed)
      send(text, trimmed)
    },
    [active, send, update],
  )

  const showPanel = useCallback(
    (t: PanelTab) => {
      setTab(t)
      if (isDesktop) setPanelOpen(true)
      else setDrawerOpen(true)
    },
    [isDesktop],
  )

  const cite = useCallback(
    (id: string) => {
      setHighlighted(null)
      showPanel('evidence')
      window.setTimeout(() => setHighlighted(id), 30)
    },
    [showPanel],
  )

  function selectConversation(id: string) {
    setActiveId(id)
    setHighlighted(null)
    setSidebarOpen(false)
  }

  function startConversation(caseId: string) {
    const existing = conversations.find((c) => c.caseId === caseId && c.messages.length === 0)
    if (existing) {
      selectConversation(existing.id)
      return
    }
    const fresh = emptyConversation(caseId)
    setConversations((prev) => [fresh, ...prev])
    selectConversation(fresh.id)
    setTab('overview')
  }

  const panel = (
    <ContextPanel
      demoCase={demoCase}
      tab={tab}
      onTab={setTab}
      sourceIds={sourceIds}
      highlighted={highlighted}
      ticket={active.ticket}
      onTicketChange={(t: TicketDraft) => update(active.id, (c) => ({ ...c, ticket: t }))}
      onPrepareTicket={() => send('Prepare a maintenance ticket.')}
      busy={busy}
      limited={limited}
      onClose={() => setPanelOpen(false)}
    />
  )

  const sidebar = (
    <Sidebar
      conversations={conversations}
      activeId={active.id}
      activeCaseId={active.caseId}
      onSelectConversation={selectConversation}
      onSelectCase={startConversation}
      onNew={() => startConversation(active.caseId)}
    />
  )

  return (
    <div className="flex h-dvh overflow-hidden bg-background">
      <aside className="hidden w-64 shrink-0 border-r border-border lg:block">{sidebar}</aside>

      <Sheet open={!isDesktop && sidebarOpen} onOpenChange={setSidebarOpen}>
        <SheetContent side="left" showCloseButton={false} className="w-72 gap-0 bg-background p-0">
          <SheetTitle className="sr-only">Navigation</SheetTitle>
          {sidebar}
        </SheetContent>
      </Sheet>

      <main className="flex min-w-0 flex-1 flex-col">
        <ChatHeader
          demoCase={demoCase}
          panelOpen={isDesktop ? panelOpen : drawerOpen}
          onOpenSidebar={() => setSidebarOpen(true)}
          onTogglePanel={() => (isDesktop ? setPanelOpen((o) => !o) : setDrawerOpen(true))}
        />
        <div className="scrollbar-thin min-h-0 flex-1 overflow-y-auto">
          <div className="mx-auto w-full max-w-3xl px-4 py-8 sm:px-6">
            {active.messages.length === 0 ? (
              <EmptyState demoCase={demoCase} onSend={(t) => send(t)} disabled={busy || limited} />
            ) : (
              <MessageList
                messages={active.messages}
                demoCase={demoCase}
                busy={busy}
                onCite={cite}
                onSend={(t) => send(t)}
                onRetry={retry}
                onOpenTicket={() => showPanel('ticket')}
              />
            )}
          </div>
        </div>
        <div className="mx-auto w-full max-w-3xl px-4 pb-4 sm:px-6 sm:pb-5">
          <Composer onSend={(t) => send(t)} busy={busy} used={used} limit={DAILY_LIMIT} />
        </div>
      </main>

      {isDesktop && panelOpen && (
        <aside id="context-panel" aria-label="Case context" className="w-[400px] shrink-0 border-l border-border bg-background xl:w-[440px]">
          {panel}
        </aside>
      )}

      <Sheet open={!isDesktop && drawerOpen} onOpenChange={setDrawerOpen}>
        <SheetContent side="right" className="w-full gap-0 bg-background p-0 sm:max-w-md">
          <SheetTitle className="sr-only">Case context</SheetTitle>
          <div className="min-h-0 flex-1 pt-8">{panel}</div>
        </SheetContent>
      </Sheet>
    </div>
  )
}
