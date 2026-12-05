'use client'
import { useEffect, useRef, useState } from 'react'
import { X } from 'lucide-react'
import { Sheet, SheetContent, SheetTitle, SheetDescription, SheetClose } from '@/components/ui/sheet'
import { fixtureChatService } from '@/lib/demo/fixtures'
import { FixtureRepository } from '@/lib/chat/fixture'
import { HttpChatRepository } from '@/lib/chat/http'
import { ProviderBanner } from './provider-banner'
import { activeAttempt } from '@/lib/chat/repository'
import { provisionalChatTitle } from '@/lib/chat/title'
import type { Conversation, DemoDrive, FrontendChatService, SourceReference } from '@/lib/demo/types'
import { ChatHeader } from './chat-header'
import { Composer } from './composer'
import { DrivePicker } from './drive-picker'
import { EmptyState } from './empty-state'
import { MessageList } from './message-list'
import { Sidebar } from './sidebar'
import { WorkspaceModeSwitch, useWorkspaceModes } from './workspace-modes'
const newChat = (): Conversation => ({ id: crypto.randomUUID(), title: 'New chat', updatedLabel: 'Just now', messages: [], selectedContext: [] })
export function WorkspaceApp({ service }: { service?: FrontendChatService }) {
  const navigation = useWorkspaceModes()
  const rememberChat = navigation?.rememberChat
  const [repository] = useState(() => service || process.env.NEXT_PUBLIC_DRIVEPULSE_FIXTURES === '1' ? new FixtureRepository(service ?? fixtureChatService) : new HttpChatRepository())
  const fixture = repository.kind === 'fixture'
  const [conversations, setConversations] = useState<Conversation[]>([])
  const [activeId, setActiveId] = useState('')
  const [drives, setDrives] = useState<DemoDrive[]>([]), [cursor, setCursor] = useState<string | null>(null)
  const [cardsLoading, setCardsLoading] = useState(true)
  const [cards, setCards] = useState<DemoDrive[]>([]), [cardsError, setCardsError] = useState('')
  const [driveLoading, setDriveLoading] = useState(false), [driveError, setDriveError] = useState('')
  const driveVersion = useRef(0), applied = useRef({ filter: '', query: '' })
  const driveAbort = useRef<AbortController | null>(null)
  const searchTimer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const [filter, setFilter] = useState(''), [query, setQuery] = useState('')
  const [ready, setReady] = useState(false), [error, setError] = useState(''), [connection, setConnection] = useState('')
  const [pickerOpen, setPickerOpen] = useState(false), [sidebarOpen, setSidebarOpen] = useState(false)
  const [source, setSource] = useState<SourceReference | null>(null)
  const [drafts, setDrafts] = useState<Record<string, string>>({}), [submitting, setSubmitting] = useState<string | null>(null)
  const pickerContent = useRef<HTMLDivElement>(null)
  const messageViewport = useRef<HTMLDivElement>(null)
  const sourceVersion = useRef(0)
  const requestKeys = useRef(new Map<string, { signature: string; id: string }>())
  const sending = useRef(new Set<string>())
  const activeRef = useRef(activeId); activeRef.current = activeId
  const chooseButton = useRef<HTMLButtonElement>(null), selectedDrives = useRef<HTMLDivElement>(null)
  const active = conversations.find(c => c.id === activeId)
  const attempt = active && activeAttempt(active)
  const currentTitle = navigation?.history.find(c => c.workspace === 'research' && c.id === activeId)?.title || active?.title
  function put(c: Conversation, preserveSelection = false) { setConversations(prev => { const old = prev.find(p => p.id === c.id); const value = preserveSelection && old ? { ...c, selectedContext: old.selectedContext } : c; return old ? prev.map(p => p.id === c.id ? value : p) : [value, ...prev] }) }
  function update(id: string, fn: (c: Conversation) => Conversation) { setConversations(prev => prev.map(c => c.id === id ? fn(c) : c)) }
  function locate(id: string) { setActiveId(id); setSidebarOpen(false); if (!fixture) { if (rememberChat) rememberChat('research', id); else window.history.replaceState(null, '', `?chat=${id}`) } }
  function startChat() { const fresh = newChat(); put(fresh); setActiveId(fresh.id); setSidebarOpen(false); setError(''); if (!fixture) { if (rememberChat) rememberChat('research', null); else window.history.replaceState(null, '', window.location.pathname) } }
  useEffect(() => {
    let live = true
    void (async () => { try {
      await repository.connect(); const chats = await repository.list(); if (!live) return
      void pageDrives()
      void repository.drives(undefined, 'true', '', 3).then(page => { if (live) setCards(page.items) }).catch(e => { if (live) setCardsError((e as Error).message) }).finally(() => { if (live) setCardsLoading(false) })
      const id = !fixture ? (navigation ? navigation.initialChats.research : new URLSearchParams(window.location.search).get('chat')) : null
      const initial = id ? await repository.read(id) : newChat()
      if (!live) return; setConversations([initial, ...chats.filter(c => c.id !== initial.id)]); setActiveId(initial.id); setReady(true)
    } catch (e) { if (live) setError((e as Error).message || 'The local backend is unavailable. Start it with the configured provider and reload.') } })()
    return () => { live = false; cancelDriveSearch() }
  }, [repository, fixture])
  useEffect(() => {
    if (!active || !attempt) return
    const abort = new AbortController(); setConnection('')
    void repository.watch(active, c => put(c, true), abort.signal, setConnection)
    return () => abort.abort() // Disconnect is intentionally not Stop.
  }, [activeId, attempt?.id, repository]) // A replay cursor belongs to the attempt, not each render.
  async function pageDrives(more = false, nextFilter = applied.current.filter, nextQuery = applied.current.query) {
    driveAbort.current?.abort()
    const abort = new AbortController(); driveAbort.current = abort
    const version = ++driveVersion.current
    if (!more) { applied.current = { filter: nextFilter, query: nextQuery }; setDrives([]); setCursor(null) }
    const criteria = { ...applied.current }
    setDriveLoading(true); setDriveError('')
    try {
      const page = await repository.drives(more ? cursor ?? undefined : undefined, criteria.filter, criteria.query, undefined, abort.signal)
      if (version !== driveVersion.current) return
      setDrives(prev => more ? [...prev, ...page.items] : page.items); setCursor(page.nextCursor)
    } catch (e) { if (version === driveVersion.current) setDriveError((e as Error).message) }
    finally { if (version === driveVersion.current) setDriveLoading(false) }
  }
  function cancelDriveSearch() {
    if (searchTimer.current !== null) clearTimeout(searchTimer.current)
    searchTimer.current = null
    // Invalidate immediately: old responses must not land during the debounce.
    driveVersion.current++
    driveAbort.current?.abort()
  }
  function searchDrives(nextFilter: string, nextQuery: string, debounce = false) {
    cancelDriveSearch()
    applied.current = { filter: nextFilter, query: nextQuery }
    setDrives([]); setCursor(null); setDriveError(''); setDriveLoading(true)
    if (debounce) searchTimer.current = setTimeout(() => {
      searchTimer.current = null
      void pageDrives()
    }, 300)
    else void pageDrives()
  }
  function toggle(d: DemoDrive) {
    if (!active) return
    const { flagged: _, ...context } = d
    update(active.id, c => ({ ...c, selectedContext: c.selectedContext.some(s => s.driveId === d.driveId) ? c.selectedContext.filter(s => s.driveId !== d.driveId) : c.selectedContext.length < 10 ? [...c.selectedContext, context] : c.selectedContext }))
  }
  function removeContext(id: string) {
    if (!active) return
    const index = active.selectedContext.findIndex(c => c.driveId === id), buttons = selectedDrives.current?.querySelectorAll('button')
    const next = buttons?.[index + 1] ?? buttons?.[index - 1] ?? chooseButton.current
    update(active.id, c => ({ ...c, selectedContext: c.selectedContext.filter(s => s.driveId !== id) })); next?.focus()
  }
  async function send(text: string) {
    if (!active || !ready || activeAttempt(active) || sending.current.has(active.id)) return
    const original = active, draft = drafts[active.id], context = structuredClone(active.selectedContext)
    sending.current.add(original.id); setSubmitting(original.id); setError('')
    let persistedId = original.id
    try {
      const chat = original.persisted ? original : await repository.create(provisionalChatTitle(text))
      // Keep an empty persisted chat after a rejected submission, allowing safe correction.
      if (!original.persisted) { put({ ...chat, selectedContext: context }); persistedId = chat.id; sending.current.add(chat.id); setSubmitting(chat.id); setDrafts(prev => ({ ...prev, [chat.id]: prev[original.id] ?? '' })); setActiveId(prev => prev === original.id ? chat.id : prev) }
      const signature = JSON.stringify([text, context])
      let request = requestKeys.current.get(chat.id)
      if (!request || request.signature !== signature) { request = { signature, id: crypto.randomUUID() }; requestKeys.current.set(chat.id, request) }
      const result = await repository.submit(chat.id, text, context, request.id); requestKeys.current.delete(chat.id); put(result, true)
      setDrafts(prev => ({ ...prev, [original.id]: prev[original.id] === draft ? '' : prev[original.id], [chat.id]: prev[chat.id] === draft ? '' : prev[chat.id] }))
      if (!fixture && [original.id, chat.id].includes(activeRef.current)) { if (rememberChat) rememberChat('research', chat.id); else window.history.replaceState(null, '', `?chat=${chat.id}`) }
    } catch (e) { setError((e as Error).message) }
    finally { sending.current.delete(original.id); sending.current.delete(persistedId); setSubmitting(null) }
  }
  async function reopen(id: string) { try { const old = conversations.find(c => c.id === id); if (!old || old.persisted) { const fresh = await repository.read(id); put({ ...fresh, selectedContext: old?.messages.length ? old.selectedContext : fresh.selectedContext }) }; locate(id); setError('') } catch (e) { setError((e as Error).message) } }
  async function stop() { if (!attempt || !active) return; try { await repository.stop(attempt.id); put(await repository.read(active.id), true) } catch (e) { setError((e as Error).message) } }
  async function retry(id: string) { if (!active) return; try { await repository.retry(id, crypto.randomUUID()); put(await repository.read(active.id), true) } catch (e) { setError((e as Error).message) } }
  async function inspect(s: SourceReference) { const version = ++sourceVersion.current; setSource({ ...s, excerpt: 'Loading stored source…' }); try { const loaded = await repository.inspect(s); if (sourceVersion.current === version) setSource(loaded) } catch (e) { if (sourceVersion.current === version) setSource({ ...s, excerpt: (e as Error).message }) } }
  async function removeChat(id: string) { setError(''); try { await repository.delete(id); setConversations(prev => prev.filter(c => c.id !== id)); if (activeRef.current === id) startChat() } catch (e) { setError(`Could not delete chat: ${(e as Error).message}`) } }
  useEffect(() => {
    if (navigation && navigation.mode !== 'research') { ++sourceVersion.current; setPickerOpen(false); setSidebarOpen(false); setSource(null) }
  }, [navigation?.mode])
  const restore = navigation?.restore
  useEffect(() => {
    if (!ready || !restore || restore.mode !== 'research') return
    setSidebarOpen(false)
    if (restore.chat && restore.chat !== activeRef.current) void reopen(restore.chat)
    else if (!restore.chat && (restore.reset || active?.persisted)) startChat()
    // Browser Back/Forward restores the matching mode's persisted chat.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [restore?.revision, ready])
  const sidebar = <Sidebar conversations={conversations} activeId={activeId} onSelectConversation={reopen} onNew={startChat} onDeleteConversation={removeChat} />
  return <div className="fixed inset-0 flex h-dvh overflow-hidden bg-background">
    <aside className="hidden w-64 shrink-0 border-r border-border lg:block">{sidebar}</aside>
    <Sheet open={sidebarOpen} onOpenChange={setSidebarOpen}><SheetContent side="left" className="w-72 gap-0 bg-background p-0"><SheetTitle className="sr-only">Chat navigation</SheetTitle><SheetDescription className="sr-only">Start a new chat or reopen a recent conversation.</SheetDescription>{error && <p role="alert" className="shrink-0 px-4 py-2 text-sm text-destructive sm:px-6">{error}</p>}{sidebar}</SheetContent></Sheet>
    <main className="flex min-h-0 min-w-0 flex-1 flex-col"><WorkspaceModeSwitch owner="research" hasMessages={Boolean(active?.messages.length)} ready={ready} busy={submitting === activeId} /><ChatHeader ready={ready} chooseButtonRef={chooseButton} title={currentTitle ?? 'New chat'} onOpenSidebar={() => setSidebarOpen(true)} onChooseDrives={() => setPickerOpen(true)} />
      <ProviderBanner provider={repository.kind} connection={connection} />
      {error && <p role="alert" className="shrink-0 px-4 py-2 text-sm text-destructive sm:px-6">{error}</p>}
      <div ref={messageViewport} data-testid="chat-scroll" className={'scrollbar-thin min-h-0 flex-1 overscroll-y-contain ' + (active?.messages.length ? 'overflow-y-auto' : 'overflow-hidden [container-type:size]')}>
        {active && (active.messages.length === 0
          ? <div className="mx-auto flex h-full min-h-0 w-full max-w-3xl items-center px-4 py-4 sm:px-6"><EmptyState drives={cards} selected={active.selectedContext} onToggle={toggle} provider={repository.kind} loading={cardsLoading} error={cardsError} /></div>
          : <div className="mx-auto w-full max-w-3xl px-4 py-8 sm:px-6"><MessageList messages={active.messages} onCite={inspect} onRetry={retry} scrollContainerRef={messageViewport} /></div>)}
      </div>
      <div className="mx-auto w-full max-w-3xl shrink-0 px-4 pb-4 sm:px-6 sm:pb-5">


        <div className="mb-3 flex max-h-28 flex-wrap gap-2 overflow-y-auto" ref={selectedDrives} role="group" aria-label="Selected drives">{active?.selectedContext.map(c => <span key={c.driveId} className="inline-flex max-w-full items-center gap-2 rounded-lg border border-border bg-lavender/50 px-2.5 py-1.5 text-xs"><span className="min-w-0 break-words">{c.serial} · {c.predictionDate}</span><button type="button" aria-label={`Remove ${c.serial}`} onClick={() => removeContext(c.driveId)} className="workspace-action rounded p-1 hover:bg-card"><X className="size-3.5" aria-hidden="true" /></button></span>)}</div>
        {active && <Composer key={active.id} onSend={send} onStop={attempt && !fixture ? stop : undefined} busy={!ready || Boolean(attempt) || submitting === active.id} value={drafts[active.id] ?? ''} onChange={value => setDrafts(prev => ({ ...prev, [active.id]: value }))} provider={repository.kind} />}
      </div>
    </main>
    <Sheet open={pickerOpen} onOpenChange={setPickerOpen}><SheetContent ref={pickerContent} initialFocus={() => pickerContent.current?.querySelector<HTMLElement>(fixture ? 'input[type="checkbox"]' : 'input') ?? true} finalFocus={chooseButton} className="[scrollbar-gutter:stable] w-full overflow-y-auto bg-background px-4 pb-4 pt-12 sm:max-w-lg"><SheetTitle>Choose drives</SheetTitle><SheetDescription>Selecting drives only changes context for future messages. Up to 10 drives.</SheetDescription>
      {!fixture && <form onSubmit={e => e.preventDefault()} className="grid shrink-0 grid-cols-1 items-start gap-2 sm:grid-cols-2"><label className="flex min-w-0 flex-col gap-1">Serial or model<input value={query} onChange={e => { const value = e.target.value; setQuery(value); searchDrives(applied.current.filter, value, true) }} className="h-9 min-w-0 w-full rounded border px-2 py-1" /></label><label className="flex min-w-0 flex-col gap-1">Saved flag<select aria-label="Saved flag" value={filter} onChange={e => { const value = e.target.value; setFilter(value); searchDrives(value, applied.current.query) }} className="h-9 min-w-0 w-full rounded border px-2 py-1"><option value="">All</option><option value="true">Model-flagged</option><option value="false">Not model-flagged</option></select></label></form>}
      {driveLoading && <p role="status">Loading drives…</p>}{driveError && <p role="alert">Could not load drives: {driveError}</p>}{!driveLoading && !driveError && !drives.length && <p>No matching drives.</p>}
      <DrivePicker drives={drives} selected={active?.selectedContext ?? []} onToggle={toggle} fixture={fixture} />{cursor && <button type="button" disabled={driveLoading} onClick={() => pageDrives(true)} className="workspace-action rounded border p-2">Load more drives</button>}<SheetClose className="workspace-action rounded-lg border border-border bg-card px-3 py-2 hover:bg-white">Done</SheetClose></SheetContent></Sheet>
    <Sheet open={source !== null} onOpenChange={open => { if (!open) { sourceVersion.current++; setSource(null) } }}><SheetContent className="w-full overflow-y-auto bg-background px-4 pb-4 pt-12 sm:max-w-lg"><SheetTitle>{source?.title}</SheetTitle><SheetDescription>{fixture ? 'Frontend fixture source · not backend evidence' : 'Stored evidence · exact historical reference'}</SheetDescription><p className="whitespace-pre-wrap break-words leading-relaxed">{source?.excerpt}</p>{source?.context.map(c => <p key={c.driveId} className="break-all text-xs text-muted-foreground">{c.serial} · {c.predictionDate}<br />Prediction: {c.predictionId}<br />Snapshot: {c.snapshotId}</p>)}</SheetContent></Sheet>
  </div>
}
