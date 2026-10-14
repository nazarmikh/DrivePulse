
'use client'
import { useRef, useState } from 'react'
import { X } from 'lucide-react'
import { Sheet, SheetContent, SheetTitle, SheetDescription, SheetClose } from '@/components/ui/sheet'
import { fixtureChatService } from '@/lib/demo/fixtures'
import type { Conversation, DemoDrive, DriveContext, FrontendChatService, SourceReference } from '@/lib/demo/types'
import { ChatHeader } from './chat-header'
import { Composer } from './composer'
import { DrivePicker } from './drive-picker'
import { EmptyState } from './empty-state'
import { MessageList } from './message-list'
import { Sidebar } from './sidebar'
const copyContext = (context: DriveContext[]) => context.map(c => ({ ...c }))
let counter = 0
const uid = () => `chat-fixture-${++counter}`
const newChat = (): Conversation => ({ id: uid(), title: 'New chat', updatedLabel: 'Just now', messages: [], selectedContext: [] })
export function WorkspaceApp({ service = fixtureChatService }: { service?: FrontendChatService }) {
  const [conversations, setConversations] = useState<Conversation[]>(() => [newChat()])
  const [activeId, setActiveId] = useState<string | null>(null)
  const [pickerOpen, setPickerOpen] = useState(false)
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [source, setSource] = useState<SourceReference | null>(null)
  const [busy, setBusy] = useState(false)
  const sending = useRef(false)
  const chooseButton = useRef<HTMLButtonElement>(null)
  const selectedDrives = useRef<HTMLDivElement>(null)
  const active = conversations.find(c => c.id === activeId) ?? conversations[0]
  const drives = service.listDrives()
  function update(id: string, fn: (c: Conversation) => Conversation) { setConversations(prev => prev.map(c => c.id === id ? fn(c) : c)) }
  function toggle(d: DemoDrive) {
    const { flagged: _flagged, ...context } = d
    update(active.id, c => ({ ...c, selectedContext: c.selectedContext.some(s => s.driveId === d.driveId) ? c.selectedContext.filter(s => s.driveId !== d.driveId) : [...c.selectedContext, context] }))
  }
  function removeContext(driveId: string) {
    const index = active.selectedContext.findIndex(c => c.driveId === driveId)
    const buttons = selectedDrives.current?.querySelectorAll('button')
    const nextFocus = buttons?.[index + 1] ?? buttons?.[index - 1] ?? chooseButton.current
    update(active.id, c => ({ ...c, selectedContext: c.selectedContext.filter(s => s.driveId !== driveId) }))
    nextFocus?.focus()
  }
  async function send(text: string) {
    if (sending.current) return
    sending.current = true; setBusy(true)
    const id = active.id, context = copyContext(active.selectedContext), userId = uid(), answerId = uid()
    const request = { text, context: copyContext(context), history: active.messages.map(m => ({ ...m, context: copyContext(m.context), sources: m.sources.map(s => ({ ...s, context: copyContext(s.context) })) })) }
    update(id, c => ({ ...c, title: c.messages.length ? c.title : text, messages: [...c.messages, { id: userId, role: 'user', text, context, sources: [] }, { id: answerId, role: 'assistant', text: 'Preparing frontend demo response…', context: copyContext(context), sources: [], status: 'loading' }] }))
    try {
      const answer = await service.submit(request)
      update(id, c => ({ ...c, messages: c.messages.map(m => m.id === answerId ? { ...m, text: answer.text, sources: answer.sources.map(s => ({ ...s, context: copyContext(s.context) })), status: 'done' } : m) }))
    } catch {
      update(id, c => ({ ...c, messages: c.messages.map(m => m.id === answerId ? { ...m, text: 'The demo response could not be prepared. Please send your question again.', status: 'error' } : m) }))
    } finally { sending.current = false; setBusy(false) }
  }
  function startChat() { const fresh = newChat(); setConversations(prev => [fresh, ...prev]); setActiveId(fresh.id); setSidebarOpen(false) }
  const sidebar = <Sidebar conversations={conversations} activeId={active.id} onSelectConversation={id => { setActiveId(id); setSidebarOpen(false) }} onNew={startChat} />
  return <div className="flex h-dvh overflow-hidden bg-background">
    <aside className="hidden w-64 shrink-0 border-r border-border lg:block">{sidebar}</aside>
    <Sheet open={sidebarOpen} onOpenChange={setSidebarOpen}><SheetContent side="left" className="w-72 gap-0 bg-background p-0"><SheetTitle className="sr-only">Chat navigation</SheetTitle><SheetDescription className="sr-only">Start a new chat or reopen a recent conversation.</SheetDescription>{sidebar}</SheetContent></Sheet>
    <main className="flex min-w-0 flex-1 flex-col"><ChatHeader chooseButtonRef={chooseButton} title={active.title} onOpenSidebar={() => setSidebarOpen(true)} onChooseDrives={() => setPickerOpen(true)} />
      <div className="scrollbar-thin min-h-0 flex-1 overflow-y-auto"><div className="mx-auto w-full max-w-3xl px-4 py-8 sm:px-6">{active.messages.length === 0 ? <EmptyState drives={drives} selected={active.selectedContext} onToggle={toggle} /> : <MessageList messages={active.messages} onCite={setSource} />}</div></div>
      <div className="mx-auto w-full max-w-3xl px-4 pb-4 sm:px-6 sm:pb-5"><div className="mb-3 flex max-h-28 flex-wrap gap-2 overflow-y-auto" ref={selectedDrives} role="group" aria-label="Selected drives">{active.selectedContext.map(c => <span key={c.driveId} className="inline-flex max-w-full items-center gap-2 rounded-lg border border-border bg-lavender/50 px-2.5 py-1.5 text-xs"><span className="min-w-0 break-words">{c.serial} · {c.predictionDate}</span><button type="button" aria-label={`Remove ${c.serial}`} onClick={() => removeContext(c.driveId)} className="rounded p-1 hover:bg-card"><X className="size-3.5" aria-hidden="true" /></button></span>)}</div><Composer key={active.id} onSend={send} busy={busy} /></div>
    </main>
    <Sheet open={pickerOpen} onOpenChange={setPickerOpen}><SheetContent className="w-full overflow-y-auto bg-background px-4 pb-4 pt-12 sm:max-w-lg"><SheetTitle>Choose drives</SheetTitle><SheetDescription>Selecting drives only changes context for future messages.</SheetDescription><DrivePicker drives={drives} selected={active.selectedContext} onToggle={toggle} /><SheetClose className="rounded-lg border border-border bg-card px-3 py-2 hover:bg-white">Done</SheetClose></SheetContent></Sheet>
    <Sheet open={source !== null} onOpenChange={open => { if (!open) setSource(null) }}><SheetContent className="w-full overflow-y-auto bg-background px-4 pb-4 pt-12 sm:max-w-lg"><SheetTitle>{source?.title}</SheetTitle><SheetDescription>Frontend fixture source · not backend evidence</SheetDescription><p className="whitespace-pre-wrap leading-relaxed">{source?.excerpt}</p>{source?.context.map(c => <p key={c.driveId} className="break-all text-xs text-muted-foreground">{c.serial} · {c.predictionDate}<br />Prediction: {c.predictionId}<br />Snapshot: {c.snapshotId}</p>)}</SheetContent></Sheet>
  </div>
}
