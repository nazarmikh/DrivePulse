import type { Conversation, DemoDrive, DriveContext, SourceReference } from '../demo/types'
import { activeAttempt, ApiError, status, type ChatRepository, type DrivePage } from './repository'

type Ref = { dataset_id: string; drive_id: string; date: string; prediction_id: string; snapshot_id: string }
type Summary = Ref & { serial: string; model: DemoDrive['model']; threshold_crossing: boolean | null }
type Citation = Record<string, unknown>
type Attempt = { id: string; text: string; status: string; sources: Citation[]; attempt_number: number; parent_id: string | null; stop_reason?: string }
type StoredChat = { id: string; title: string; updated_at: string; messages?: { id: string; text: string; request_id: string; context: Ref[]; attempts: Attempt[] }[] }
const reference = (c: DriveContext): Ref => ({ dataset_id: c.datasetId!, drive_id: c.driveId, date: c.predictionDate, prediction_id: c.predictionId, snapshot_id: c.snapshotId })
const drive = (r: Summary): DemoDrive => ({ datasetId: r.dataset_id, driveId: r.drive_id, predictionId: r.prediction_id,
  predictionDate: r.date, snapshotId: r.snapshot_id, serial: r.serial, model: r.model, flagged: r.threshold_crossing })
const key = (r: Ref) => JSON.stringify([r.dataset_id, r.drive_id, r.date, r.prediction_id, r.snapshot_id])

export class HttpChatRepository implements ChatRepository {
  readonly kind: 'scripted' | 'anthropic'
  private mode = process.env.NEXT_PUBLIC_DRIVEPULSE_PROVIDER || 'scripted'
  private catalog = new Map<string, DriveContext>()
  private replay = new Map<string, { cursor: number; text: string; citations: Citation[] }>()
  constructor(private base = process.env.NEXT_PUBLIC_DRIVEPULSE_API_URL || 'http://127.0.0.1:8000') {
    if (this.mode !== 'scripted' && this.mode !== 'anthropic') throw new ApiError('invalid_provider', 'Choose scripted or anthropic explicitly.')
    this.kind = this.mode
  }
  private async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const response = await fetch(this.base + path, { ...init, cache: 'no-store', headers: {
      'Content-Type': 'application/json', 'X-DrivePulse-Mode': this.kind, ...init.headers } })
    if (!response.ok) {
      const data = await response.json().catch(() => ({}))
      throw new ApiError(data.error?.code || 'http_error', data.error?.message || `Backend request failed (${response.status}).`)
    }
    return response.status === 204 ? undefined as T : response.json()
  }
  async connect() {
    const config = await this.request<{ provider_mode: string }>('/configuration')
    if (config.provider_mode !== this.kind) throw new ApiError('provider_mode_mismatch', 'The backend provider differs from this workspace. Restart with matching explicit provider settings.')
  }
  async drives(cursor = '', flagged = '', query = '', limit = 20, signal?: AbortSignal): Promise<DrivePage> {
    const q = new URLSearchParams({ limit: String(limit), q: query })
    if (cursor) q.set('cursor', cursor)
    if (flagged) q.set('flagged', flagged)
    const page = await this.request<{ items: Summary[]; next_cursor: string | null }>('/drives?' + q, { signal })
    for (const r of page.items) this.catalog.set(key(r), drive(r))
    return { items: page.items.map(drive), nextCursor: page.next_cursor }
  }
  private async context(r: Ref): Promise<DriveContext> {
    const cached = this.catalog.get(key(r)); if (cached) return { ...cached }
    const page = await this.request<{ items: Summary[] }>('/drives?' + new URLSearchParams({ drive_id: r.drive_id, limit: '1' }))
    const item = page.items.find(d => key(d) === key(r))
    const value: DriveContext = item ? drive(item) : { datasetId: r.dataset_id, driveId: r.drive_id, serial: `Drive ${r.drive_id.slice(0, 10)}`,
      model: 'Historical reference', predictionDate: r.date, predictionId: r.prediction_id, snapshotId: r.snapshot_id }
    this.catalog.set(key(r), value); return { ...value }
  }
  private sources(a: Attempt, context: DriveContext[]): SourceReference[] {
    return a.sources.map((c, index) => {
      const labels: Record<string, string> = { get_prediction: 'Prediction', explain_prediction: 'Feature contributions', get_smart_history: 'SMART history', get_drive_evidence: 'Drive metadata and notes', get_model_performance: 'Model scope and limitations', get_model_features: 'Model input features' }
      const label = String(c.title || labels[String(c.tool)] || 'Stored evidence')
      const selected = context.find(d => d.driveId === c.drive_id)
      const identity = c.drive_id ? selected?.serial || `Drive ${String(c.drive_id).slice(0, 10)}` : ''
      const parameters = c.parameters as { attributes?: number[]; days?: number; top_n?: number } | undefined
      const detail = c.tool === 'get_smart_history' && parameters?.attributes ? `SMART ${parameters.attributes.join(', ')} · ${parameters.days} days` : c.tool === 'explain_prediction' && parameters?.top_n ? `top ${parameters.top_n}` : c.kind === 'document' ? String(c.section || (c.page ? `p. ${c.page}` : '')) : ''
      return { id: `${a.id}:${index}`, title: [label, identity, detail].filter(Boolean).join(' · '),
      excerpt: String(c.excerpt || ''), context: context.filter(d => !c.drive_id || d.driveId === c.drive_id),
      attemptId: a.id, index, kind: String(c.kind) }
    })
  }
  private async decode(raw: StoredChat): Promise<Conversation> {
    const messages = []
    for (const m of raw.messages || []) {
      const context = await Promise.all(m.context.map(r => this.context(r)))
      messages.push({ id: m.id, role: 'user' as const, text: m.text, context, sources: [] })
      for (const a of m.attempts) messages.push({ id: a.id, role: 'assistant' as const, text: a.text, context,
        sources: this.sources(a, context), status: status(a.status), attemptNumber: a.attempt_number,
        parentId: a.parent_id, reason: a.stop_reason })
    }
    return { persisted: true, id: raw.id, title: raw.title, updatedLabel: 'Saved locally', messages,
      selectedContext: messages.filter(m => m.role === 'user').at(-1)?.context || [] }
  }
  async list() { return Promise.all((await this.request<StoredChat[]>('/conversations')).map(c => this.decode(c))) }
  async create(title: string) { return this.decode(await this.request<StoredChat>('/conversations', { method: 'POST', body: JSON.stringify({ title: title.slice(0, 200), auto_title: true }) })) }
  async read(id: string) { return this.decode(await this.request<StoredChat>('/conversations/' + id)) }
  async delete(id: string) { await this.request('/conversations/' + id, { method: 'DELETE' }) }
  async submit(id: string, text: string, context: DriveContext[], requestId: string) {
    try {
      await this.request('/conversations/' + id + '/messages', { method: 'POST', body: JSON.stringify({ request_id: requestId, text, context: context.map(reference) }) })
    } catch (error) {
      // An interrupted HTTP response is not permission to submit another question.
      if (!(error instanceof ApiError)) {
        const saved = await this.request<StoredChat>('/conversations/' + id)
        if (saved.messages?.some(m => m.request_id === requestId)) return this.decode(saved)
      }
      throw error
    }
    return this.read(id)
  }
  async stop(id: string) { await this.request('/attempts/' + id + '/stop', { method: 'POST' }) }
  async retry(id: string, requestId: string) { await this.request('/attempts/' + id + '/retry', { method: 'POST', body: JSON.stringify({ request_id: requestId }) }) }
  async inspect(source: SourceReference) {
    const value = await this.request<{ body: string }>('/attempts/' + source.attemptId + '/sources/' + source.index)
    return { ...source, excerpt: value.body }
  }
  async watch(chat: Conversation, update: (chat: Conversation) => void, signal: AbortSignal, connection: (message: string) => void) {
    const attempt = activeAttempt(chat); if (!attempt) return
    let state = this.replay.get(attempt.id)
    if (!state) { state = { cursor: 0, text: '', citations: [] }; this.replay.set(attempt.id, state) }
    let baseline = attempt.text.length
    while (!signal.aborted) {
      try {
        const response = await fetch(`${this.base}/attempts/${attempt.id}/events?after=${state.cursor}`, {
          signal, headers: { 'X-DrivePulse-Mode': this.kind }, cache: 'no-store' })
        if (!response.ok || !response.body) throw new Error('Event stream unavailable')
        connection('')
        const reader = response.body.getReader(), decoder = new TextDecoder()
        let buffer = '', terminal = false
        try {
          while (!signal.aborted) {
            const part = await reader.read(); if (part.done) break
            buffer += decoder.decode(part.value, { stream: true }).replace(/\r\n/g, '\n')
            let boundary: number
            while ((boundary = buffer.indexOf('\n\n')) >= 0) {
              const frame = buffer.slice(0, boundary); buffer = buffer.slice(boundary + 2)
              const lines = frame.split('\n'), event = lines.find(l => l.startsWith('event:'))?.slice(6).trim()
              const seq = Number(lines.find(l => l.startsWith('id:'))?.slice(3).trim() || 0)
              const data = lines.filter(l => l.startsWith('data:')).map(l => l.slice(5).trimStart()).join('\n')
              if (!data) continue
              if (event === 'snapshot' || event === 'terminal' || event === 'deleted') { terminal = true; break }
              if (seq <= state.cursor) continue
              const value = JSON.parse(data)
              if (event === 'text_reset') { state.text = ''; baseline = 0 }
              if (event === 'text_delta') state.text += value.text
              if (event === 'citation' && !state.citations.some(c => JSON.stringify(c) === JSON.stringify(value))) state.citations.push(value)
              state.cursor = seq
              if (event === 'text_reset' || state.text.length >= baseline) update({ ...chat, messages: chat.messages.map(m => m.id !== attempt.id ? m : {
                ...m, text: state!.text, sources: this.sources({ id: m.id, text: state!.text, sources: state!.citations,
                  status: 'running', parent_id: m.parentId || null, attempt_number: m.attemptNumber || 1 }, m.context) }) })
            }
            if (terminal) break
          }
        } finally { await reader.cancel().catch(() => {}); reader.releaseLock() }
        if (terminal && !signal.aborted) { update(await this.read(chat.id)); return }
      } catch (error) { if (signal.aborted) return; connection('Stream disconnected. Reconnecting without resubmitting.'); }
      if (!signal.aborted) await new Promise(resolve => setTimeout(resolve, 300))
    }
  }
}
