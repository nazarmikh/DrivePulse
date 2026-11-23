import type { Conversation, DemoDrive, DriveContext, Message, SourceReference } from '../demo/types'

export interface DrivePage { items: DemoDrive[]; nextCursor: string | null }
export interface ChatRepository {
  kind: 'scripted' | 'anthropic' | 'fixture'
  connect(): Promise<void>
  drives(cursor?: string, flagged?: string, query?: string, limit?: number, signal?: AbortSignal): Promise<DrivePage>
  list(): Promise<Conversation[]>
  create(title: string): Promise<Conversation>
  read(id: string): Promise<Conversation>
  delete(id: string): Promise<void>
  submit(id: string, text: string, context: DriveContext[], requestId: string): Promise<Conversation>
  stop(id: string): Promise<void>
  retry(id: string, requestId: string): Promise<void>
  inspect(source: SourceReference): Promise<SourceReference>
  watch(chat: Conversation, update: (chat: Conversation) => void, signal: AbortSignal, connection: (message: string) => void): Promise<void>
}
export class ApiError extends Error {
  constructor(public code: string, message: string) { super(message) }
}
export type Status = NonNullable<Message['status']>
export const status = (value: string): Status => ({ queued: 'loading', running: 'loading', completed: 'done',
  failed: 'error', stopped: 'stopped', incomplete: 'incomplete', interrupted: 'interrupted' }[value] as Status) ?? 'error'
export const activeAttempt = (chat: Conversation) => chat.messages.findLast(m => m.role === 'assistant' && m.status === 'loading')
