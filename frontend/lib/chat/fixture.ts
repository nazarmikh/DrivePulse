import type { Conversation, FrontendChatService, DriveContext, SourceReference } from '../demo/types'
import type { ChatRepository } from './repository'
export class FixtureRepository implements ChatRepository {
  kind = 'fixture' as const
  private chats = new Map<string, Conversation>()
  constructor(private service: FrontendChatService) {}
  async connect() {}
  async drives(_cursor?: string, flagged = '', query = '', limit = 20, _signal?: AbortSignal) { return { items: [...this.service.listDrives()].filter(d => (!flagged || String(d.flagged) === flagged) && `${d.serial} ${d.model}`.toLowerCase().includes(query.toLowerCase())).slice(0, limit), nextCursor: null } }
  async list() { return [...this.chats.values()] }
  async create(title: string) { const c: Conversation = { id: crypto.randomUUID(), title, updatedLabel: 'Just now', messages: [], selectedContext: [], persisted: true }; this.chats.set(c.id, c); return c }
  async read(id: string) { return structuredClone(this.chats.get(id)!) }
  async delete(id: string) { this.chats.delete(id) }
  async submit(id: string, text: string, context: DriveContext[]) {
    const c = this.chats.get(id)!, history = structuredClone(c.messages), answer = crypto.randomUUID()
    c.selectedContext = structuredClone(context)
    c.messages.push({ id: crypto.randomUUID(), role: 'user', text, context: structuredClone(context), sources: [] }, { id: answer, role: 'assistant', text: 'Preparing frontend demo response…', context: structuredClone(context), sources: [], status: 'loading' })
    void this.service.submit({ text, context: structuredClone(context), history }).then(r => { Object.assign(c.messages.find(m => m.id === answer)!, r, { status: 'done' }) }).catch(() => { Object.assign(c.messages.find(m => m.id === answer)!, { text: 'The demo response could not be prepared. Please send your question again.', status: 'error' }) })
    return this.read(id)
  }
  async stop() {}
  async retry() {}
  async inspect(s: SourceReference) { return s }
  async watch(c: Conversation, update: (c: Conversation) => void, signal: AbortSignal) {
    while (!signal.aborted) { const fresh = await this.read(c.id); update(fresh); if (!fresh.messages.some(m => m.status === 'loading')) return; await new Promise(r => setTimeout(r, 30)) }
  }
}
