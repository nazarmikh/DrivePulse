'use client'
import { useCallback, useEffect, useRef, useState } from 'react'
import { Plus, X } from 'lucide-react'
import { Composer } from '@/components/workspace/composer'
import { ChatHeader } from '@/components/workspace/chat-header'
import { ProviderBanner } from '@/components/workspace/provider-banner'
import { LogoMark } from '@/components/brand/logo'
import { Sidebar } from '@/components/workspace/sidebar'
import { WorkspaceModeSwitch, useWorkspaceModes } from '@/components/workspace/workspace-modes'
import { AssistantMarkdown } from '@/components/workspace/assistant-markdown'
import { provisionalChatTitle } from '@/lib/chat/title'
import { Sheet, SheetContent, SheetTitle, SheetDescription } from '@/components/ui/sheet'
import { uploadRequest, watchUpload, currentAttempt, mode, type Report, type Preview, type Chat, type Attempt } from '@/lib/uploads'

const action = 'workspace-action rounded-lg border border-border bg-card px-3 py-2 text-sm hover:bg-secondary disabled:opacity-50'
const observed = (date: string | null) => date ? new Date(date).toLocaleString() : 'Observation time unknown'

export function UploadedWorkspace() {
  const navigation = useWorkspaceModes(), rememberChat = navigation?.rememberChat, refreshHistory = navigation?.refreshHistory
  const [ready, setReady] = useState(false), [sidebarOpen, setSidebarOpen] = useState(false)
  const [reports, setReports] = useState<Report[]>([]), [chats, setChats] = useState<Chat[]>([]), [chat, setChat] = useState<Chat | null>(null)
  const [selected, setSelected] = useState<string[]>([]), [drafts, setDrafts] = useState<Record<string, string>>({})
  const [error, setError] = useState(''), [connection, setConnection] = useState(''), [pending, setPending] = useState(false)
  const [preview, setPreview] = useState<Preview | null>(null), [model, setModel] = useState(''), [label, setLabel] = useState('')
  const [pendingReport, setPendingReport] = useState<{ bytes: ArrayBuffer; filename: string } | null>(null)
  const [time, setTime] = useState(''), [target, setTarget] = useState(''), [hdd, setHdd] = useState(false), [next, setNext] = useState<number | null>(null)
  const [source, setSource] = useState<{ title: string; body: string } | null>(null)
  const activeId = useRef<string | null>(null), viewport = useRef<HTMLDivElement>(null), fileInput = useRef<HTMLInputElement>(null)
  const fileVersion = useRef(0), sourceVersion = useRef(0)
  const currentTitle = navigation?.history.find(c => c.workspace === 'uploads' && c.id === chat?.id)?.title || chat?.title
  const active = currentAttempt(chat), draftKey = chat?.id || 'new', draft = drafts[draftKey] || ''
  const setDraft = (value: string) => setDrafts(v => ({ ...v, [draftKey]: value }))
  const refreshList = useCallback(async () => { setChats(await uploadRequest<Chat[]>('/conversations')); void refreshHistory?.() }, [refreshHistory])
  const loadReports = useCallback(async (offset = 0) => {
    const page = await uploadRequest<{ items: Report[]; next_offset: number | null }>('/reports?offset=' + offset)
    setReports(old => offset ? [...old, ...page.items] : page.items); setNext(page.next_offset)
  }, [])
  const readChat = useCallback(async (id: string) => {
    const value = await uploadRequest<Chat>('/conversations/' + id)
    if (activeId.current === id) setChat(value)
    return value
  }, [])
  const openChat = useCallback(async (id: string) => {
    activeId.current = id; setError(''); setConnection('')
    try {
      const value = await readChat(id)
      if (activeId.current !== id) return
      setSelected(value.messages?.at(-1)?.context.map(c => c.report_id) || [])
      if (rememberChat) rememberChat('uploads', id); else window.history.replaceState(null, '', '/uploads?chat=' + id)
    } catch (e) { setError(String(e)) }
  }, [readChat, rememberChat])
  useEffect(() => {
    let live = true
    async function init() {
      try {
        const config = await uploadRequest<{ provider_mode: string }>('/configuration')
        if (config.provider_mode !== mode) throw new Error('Backend provider does not match this workspace')
        if (!live) return
        await Promise.all([loadReports(), refreshList()])
        const id = navigation ? navigation.initialChats.uploads : new URLSearchParams(window.location.search).get('chat'); if (id && live) await openChat(id)
        if (live) setReady(true)
      } catch (e) { if (live) setError(String(e)) }
    }
    void init(); return () => { live = false }
  }, [loadReports, refreshList, openChat])
  useEffect(() => {
    if (!active || !chat) return
    const controller = new AbortController(), id = chat.id
    void watchUpload(id, active, controller.signal, a => {
      if (activeId.current !== id) return
      setChat(old => old && ({ ...old, messages: old.messages?.map(m => ({ ...m, attempts: m.attempts.map(v => v.id === a.id ? a : v) })) }))
    }, async () => { await readChat(id); await refreshList() }, setConnection)
    return () => controller.abort() // Switching chats disconnects viewing, never generation.
    // A generation's identity, rather than each streamed text update, owns the subscription.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active?.id, chat?.id, readChat, refreshList])
  useEffect(() => { viewport.current?.scrollTo({ top: viewport.current.scrollHeight, behavior: 'instant' }) }, [chat?.messages?.length, active?.text])
  async function perform(task: () => Promise<void>) { setError(''); try { await task() } catch (e) { setError(String(e)) } }
  async function chooseFile(file: File | undefined) {
    if (!file) return
    if (fileInput.current) fileInput.current.value = '' // Allow retry/cancel and reselect of the same file.
    const version = ++fileVersion.current
    setPreview(null); setPendingReport(null); setError('')
    try {
      if (!file.name.toLowerCase().endsWith('.json') || file.size > 2 * 1024 * 1024) throw new Error('Choose a smartctl .json report up to 2 MiB')
      const bytes = await file.arrayBuffer(), value = await uploadRequest<Preview>('/reports/preview', { method: 'POST', body: bytes })
      if (version !== fileVersion.current) return
      const name = Array.from(file.name)
      const filename = name.length <= 200 ? file.name : name.slice(0, 194).join('') + '…' + file.name.slice(-5)
      setPendingReport({ bytes, filename }); setPreview(value); setModel(value.model || ''); setLabel(''); setTime(''); setTarget(''); setHdd(false)
    } catch (e) { if (version === fileVersion.current) setError(String(e)) }
  }
  async function confirmImport() {
    if (!preview || !pendingReport) return
    setPending(true)
    await perform(async () => {
      const q = new URLSearchParams({ confirmed: 'true' })
      if (!preview.model) q.set('model', model)
      q.set('label', label.trim() || pendingReport.filename)
      if (time) q.set('observed_at', time)
      if (target) q.set('drive_id', target)
      if (hdd) q.set('confirm_hdd', 'true')
      const result = await uploadRequest<{ report: Report }>('/reports?' + q, { method: 'POST', body: pendingReport.bytes })
      await loadReports(); setSelected(old => [...new Set([...old, result.report.report_id])].slice(0, 10)); setPreview(null); setPendingReport(null)
      if (fileInput.current) fileInput.current.value = ''
    }); setPending(false)
  }
  async function send(text: string) {
    if (pending || active || !ready || !text.trim()) return
    setPending(true); const question = text, context = selected.map(report_id => ({ report_id })), requestId = crypto.randomUUID()
    await perform(async () => {
      let current = chat
      if (!current) {
        current = await uploadRequest<Chat>('/conversations', { method: 'POST', body: JSON.stringify({ title: provisionalChatTitle(question), auto_title: true }) })
        activeId.current = current.id; setChat(current); if (rememberChat) rememberChat('uploads', current.id); else window.history.replaceState(null, '', '/uploads?chat=' + current.id)
      }
      try { await uploadRequest('/conversations/' + current.id + '/messages', { method: 'POST', body: JSON.stringify({ request_id: requestId, text: question, context }) }) }
      catch (e) {
        const saved = await uploadRequest<Chat & { messages?: { request_id?: string }[] }>('/conversations/' + current.id)
        if (!saved.messages?.some(m => m.request_id === requestId)) throw e
      }
      setDrafts(v => ({ ...v, [draftKey]: '', [current!.id]: '' })); await readChat(current.id); await refreshList()
    }); setPending(false)
  }
  async function retry(id: string) { setPending(true); await perform(async () => { await uploadRequest('/attempts/' + id + '/retry', { method: 'POST', body: JSON.stringify({ request_id: crypto.randomUUID() }) }); if (chat) await readChat(chat.id) }); setPending(false) }
  function newChat() { setSidebarOpen(false); activeId.current = null; setChat(null); setSelected([]); setConnection(''); setError(''); if (rememberChat) rememberChat('uploads', null); else window.history.replaceState(null, '', '/uploads') }
  useEffect(() => {
    if (navigation && navigation.mode !== 'uploads') { ++sourceVersion.current; setSource(null); setSidebarOpen(false) }
  }, [navigation?.mode])
  const restore = navigation?.restore
  useEffect(() => {
    if (!ready || !restore || restore.mode !== 'uploads') return
    setSidebarOpen(false)
    if (restore.chat && restore.chat !== activeId.current) void openChat(restore.chat)
    else if (!restore.chat && (restore.reset || activeId.current)) newChat()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [restore?.revision, ready])
  useEffect(() => { if (preview) viewport.current?.scrollTo({ top: 0, behavior: 'instant' }) }, [preview])
  const sidebar = <Sidebar conversations={chats.map(c => ({ id: c.id, title: c.title, persisted: true, updatedLabel: 'Saved locally', messages: [], selectedContext: [] }))} activeId={chat?.id || ''} onNew={newChat} onSelectConversation={id => { setSidebarOpen(false); void openChat(id) }} onDeleteConversation={id => void perform(async () => { await uploadRequest('/conversations/' + id, { method: 'DELETE' }); if (activeId.current === id) newChat(); await refreshList() })} />
  const identities = [...new Map(reports.map(r => [r.drive_id, r])).values()]
  return <div className="fixed inset-0 flex h-dvh min-h-0 overflow-hidden bg-background text-foreground">
    <aside className="hidden w-64 shrink-0 border-r border-border lg:block">{sidebar}</aside>
    <Sheet open={sidebarOpen} onOpenChange={setSidebarOpen}><SheetContent side="left" className="w-72 gap-0 bg-background p-0"><SheetTitle className="sr-only">Chat navigation</SheetTitle><SheetDescription className="sr-only">Start a new chat or open a saved research or uploaded-report conversation.</SheetDescription>{sidebar}</SheetContent></Sheet>
    <main className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden">
      <WorkspaceModeSwitch owner="uploads" hasMessages={Boolean(chat?.messages?.length)} ready={ready} busy={pending} />
      <ChatHeader title={currentTitle || 'Your HDD reports'} subtitle="Uploaded evidence · no prediction model or SHAP" onOpenSidebar={() => setSidebarOpen(true)} />
      <ProviderBanner provider={mode === 'anthropic' ? 'anthropic' : 'scripted'} connection={connection} />
      {error && <p role="alert" className="shrink-0 px-4 py-2 text-sm text-destructive sm:px-6">{error}</p>}
      <div ref={viewport} data-testid="uploaded-scroll" className="scrollbar-thin min-h-0 flex-1 overflow-y-auto overscroll-y-contain px-4 py-8 sm:px-6">
        <div className="mx-auto max-w-3xl">
          {preview && <section aria-label="Report preview" className="mb-6 rounded-xl border border-border bg-card p-4"><h2 className="font-semibold">Preview report</h2><p>{preview.model || 'Model missing'} · {preview.attribute_count} SMART {preview.attribute_count === 1 ? 'attribute' : 'attributes'}</p><p className="text-sm">{observed(preview.observed_at)}</p><ul className="my-3 list-disc pl-5 text-sm text-muted-foreground">{preview.warnings.map(w => <li key={w}>{w}</li>)}</ul>
            {!preview.model && <label className="mb-2 block text-sm">Exact model<input aria-label="Exact model" value={model} onChange={e => setModel(e.target.value)} className="mt-1 w-full rounded border p-2" maxLength={200} /></label>}
            <label className="mb-2 block text-sm">Optional report label<input aria-label="Optional report label" placeholder={pendingReport?.filename} value={label} onChange={e => setLabel(e.target.value)} className="mt-1 w-full rounded border p-2" maxLength={200} /></label>
            {!preview.observed_at && <label className="mb-2 block text-sm">Observation time (optional, ISO with timezone)<input aria-label="Observation time" placeholder="2026-12-01T10:00:00+01:00" value={time} onChange={e => setTime(e.target.value)} className="mt-1 w-full rounded border p-2" /></label>}
            {!preview.serial && <label className="mb-2 block text-sm">Associate with drive<select aria-label="Associate with drive" value={target} onChange={e => setTarget(e.target.value)} className="mt-1 w-full rounded border p-2"><option value="">Create a separate drive</option>{identities.map(r => <option key={r.drive_id} value={r.drive_id}>{r.drive_label || r.label} · {r.model}</option>)}</select></label>}
            {preview.media_confirm_required && <label className="mb-3 flex items-center gap-2 text-sm"><input type="checkbox" checked={hdd} onChange={e => setHdd(e.target.checked)} />I confirm this report is from a rotating HDD</label>}
            <div className="flex gap-2"><button type="button" className={action} disabled={pending || !model.trim() || (preview.media_confirm_required && !hdd)} onClick={() => void confirmImport()}>Confirm import</button><button type="button" className={action} disabled={pending} onClick={() => { ++fileVersion.current; setPreview(null); setPendingReport(null) }}>Cancel import</button></div>
          </section>}
          <details open={!chat?.messages?.length} className="mb-6 rounded-xl border border-border p-4"><summary className="cursor-pointer text-sm font-medium">Choose uploaded reports ({selected.length}/10)</summary><p className="mt-2 text-xs text-muted-foreground">smartctl JSON · ATA/SATA HDDs · up to 2 MiB per file. One report is one observation. <a href="/examples/smartctl-hdd.json" download className="workspace-action rounded underline">Download redacted example</a></p>
            {!reports.length && <p className="mt-3 text-sm">Upload a report to investigate your HDD. No predictions or SHAP are required.</p>}
            <fieldset className="mt-3 space-y-3"><legend className="sr-only">Available uploaded reports</legend>{reports.map(r => <div key={r.report_id} className="flex items-start gap-2"><label className="flex min-w-0 flex-1 gap-2 text-sm"><input type="checkbox" className="mt-1" checked={selected.includes(r.report_id)} disabled={!selected.includes(r.report_id) && selected.length >= 10} onChange={e => setSelected(old => e.target.checked ? [...old, r.report_id] : old.filter(v => v !== r.report_id))} /><span className="min-w-0 break-words">{r.label}{r.label !== r.model ? ' · ' + r.model : ''}<span className="block text-xs text-muted-foreground">{observed(r.observed_at)} · {r.available_attribute_ids.length} {r.available_attribute_ids.length === 1 ? 'attribute' : 'attributes'}</span></span></label><button type="button" className="workspace-action rounded p-1" aria-label={'Delete report ' + r.label} onClick={() => { if (window.confirm('Delete this report? Its saved sources will become unavailable.')) void perform(async () => { await uploadRequest('/reports/' + r.report_id, { method: 'DELETE' }); setSelected(old => old.filter(v => v !== r.report_id)); await loadReports() }) }}><X size={15} /></button></div>)}</fieldset>
            {next !== null && <button type="button" className={action + ' mt-3'} onClick={() => void perform(() => loadReports(next))}>More reports</button>}
            {selected.length > 0 && <button type="button" className={action + ' mt-3'} onClick={() => setSelected([])}>Clear selection</button>}
          </details>
          <ol aria-label="Uploaded conversation" className="flex flex-col gap-8">{chat?.messages?.map(m => <li key={m.id}><div className="mb-8 ml-auto max-w-[85%] rounded-2xl rounded-br-md bg-secondary px-4 py-2.5 text-secondary-foreground"><p className="whitespace-pre-wrap break-words leading-relaxed">{m.text}</p><p className="mt-2 text-xs text-muted-foreground">{m.context.map(c => c.label + ' · ' + observed(c.observed_at)).join('; ') || 'General question · no reports attached'}</p></div>{m.attempts.map(a => <section key={a.id} data-attempt-status={a.status} className="mb-8 flex min-w-0 gap-3 last:mb-0 sm:gap-4"><LogoMark className="mt-0.5 size-7 shrink-0" /><div className="min-w-0 flex-1 text-[15px]"><span className="sr-only">DrivePulse assistant:</span><AssistantMarkdown text={a.text} />{['queued', 'running'].includes(a.status) ? <p role="status" className="mt-2 text-xs text-muted-foreground">Preparing response</p> : a.status !== 'completed' && <p className="text-sm">Response {a.status} · incomplete ({a.stop_reason})</p>}<p className="mt-2 text-xs text-muted-foreground">Attempt {a.attempt_number}</p>
            {!!a.sources.length && <div className="mt-3 flex flex-wrap gap-2 text-xs text-muted-foreground">Sources: {a.sources.map((s, i) => <button type="button" key={i} className="workspace-action rounded text-left underline underline-offset-2 hover:text-foreground" onClick={() => { const version = ++sourceVersion.current; void perform(async () => { const value = await uploadRequest<{ title: string; body: string }>('/attempts/' + a.id + '/sources/' + i); if (sourceVersion.current === version) setSource(value) }) }}>{s.title}</button>)}</div>}
            {!active && !pending && !['completed', 'queued', 'running'].includes(a.status) && a === chat?.messages?.at(-1)?.attempts.at(-1) && <button type="button" className={action + ' mt-2'} onClick={() => void retry(a.id)}>Retry response</button>}
          </div></section>)}</li>)}</ol>
        </div>
      </div>
      <div className="mx-auto w-full max-w-3xl shrink-0 px-4 pb-4 sm:px-6 sm:pb-5">
        <div role="group" aria-label="Selected reports" className="mb-3 flex max-h-28 flex-wrap gap-2 overflow-y-auto">{selected.map(id => {
          const report = reports.find(r => r.report_id === id) || chat?.messages?.flatMap(message => message.context).find(context => context.report_id === id)
          return <span key={id} className="inline-flex max-w-full items-center gap-2 rounded-lg border border-border bg-lavender/50 px-2.5 py-1.5 text-xs"><span className="min-w-0 break-words">{report?.label || 'Selected report'} · {observed(report?.observed_at || null)}</span><button type="button" aria-label={'Remove report ' + (report?.label || id)} onClick={() => setSelected(old => old.filter(value => value !== id))} className="workspace-action rounded p-1 hover:bg-card"><X className="size-3.5" aria-hidden="true" /></button></span>
        })}</div>
        <Composer id="uploaded-question" label="Ask about uploaded reports" testId="uploaded-composer" maxLength={8192} provider={mode === 'anthropic' ? 'anthropic' : 'scripted'} value={draft} onChange={setDraft} busy={!ready || pending || Boolean(active)} onSend={text => void send(text)}
          onStop={active ? async () => { await perform(async () => { await uploadRequest('/attempts/' + active.id + '/stop', { method: 'POST' }); if (chat) await readChat(chat.id) }) } : undefined}
          attachment={<><input ref={fileInput} disabled={pending} type="file" accept=".json,application/json" className="sr-only" aria-label="Upload smartctl JSON report" onChange={e => void chooseFile(e.target.files?.[0])} /><button type="button" aria-label="Upload report" title="Attach a smartctl JSON report" disabled={pending} className="workspace-action flex size-8 shrink-0 items-center justify-center rounded-full text-muted-foreground hover:bg-secondary disabled:opacity-50" onClick={() => fileInput.current?.click()}><Plus className="size-5" aria-hidden="true" /></button></>} />
      </div>
    </main>
    <Sheet open={!!source} onOpenChange={open => { if (!open) setSource(null) }}><SheetContent className="overflow-y-auto p-5"><SheetTitle>{source?.title || 'Uploaded source'}</SheetTitle><SheetDescription>Stored uploaded evidence or retrieved official documentation.</SheetDescription><pre className="mt-4 whitespace-pre-wrap break-words text-xs">{source?.body}</pre></SheetContent></Sheet>
  </div>
}
