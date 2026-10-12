export type CaseStatus = 'alert' | 'persistent' | 'watch' | 'cleared'

export type SmartKey = 'smart_5' | 'smart_197' | 'smart_198' | 'smart_199' | 'smart_194'

export type StorageSystem = 'Storage Pod 6.0' | 'Storage Pod 5.0'

export interface Contributor {
  feature: string
  label: string
  value: number
  observed: string
}

export interface DemoCase {
  id: string
  label: string
  blurb: string
  serial: string
  model: string
  vendor: string
  capacity: string
  analysisDate: string
  powerOnHours: number
  score: number
  threshold: number
  status: CaseStatus
  scoreHistory: number[]
  telemetry: Record<SmartKey, number[]>
  contributors: Contributor[]
  baseValue: number
  asset: {
    assetId: string
    datacenter: string
    rack: string | null
    pod: string | null
    bay: string | null
    storageSystem: StorageSystem | null
  }
  warranty: { status: 'active' | 'expiring' | 'expired'; until: string } | null
  spare: { qty: number; location: string } | null
  explainSummary: string
  explainNote?: string
}

export type SourceKind = 'telemetry' | 'model' | 'record' | 'doc'

export interface Source {
  id: string
  kind: SourceKind
  title: string
  meta: string
  excerpt: string
}

export interface ActivityStep {
  label: string
  tool: string
  detail: string
}

export type Block =
  | { type: 'text'; text: string }
  | { type: 'list'; items: string[] }
  | {
      type: 'metrics'
      title: string
      rows: { label: string; from: string; to: string; trend: 'up' | 'flat' | 'down' }[]
      sourceId: string
    }
  | {
      type: 'procedure'
      title: string
      system: string
      steps: string[]
      sourceId: string
    }
  | {
      type: 'checklist'
      title: string
      items: { label: string; status: 'ok' | 'warn' | 'missing'; detail: string }[]
    }
  | { type: 'question'; prompt: string; options: string[]; answered?: string }
  | { type: 'ticket-ready'; title: string }
  | { type: 'error'; text: string; retryPrompt: string }
  | { type: 'suggestions'; items: string[] }

export interface UserMessage {
  id: string
  role: 'user'
  text: string
}

export interface AssistantMessage {
  id: string
  role: 'assistant'
  status: 'running' | 'done' | 'failed'
  activity: ActivityStep[]
  activityDone: number
  blocks: Block[]
  sources: string[]
}

export type Message = UserMessage | AssistantMessage

export interface TicketDraft {
  title: string
  priority: string
  asset: string
  evidence: string
  procedure: string
  prerequisites: string
  missing: string
  sources: string[]
  updatedAt: string
}

export interface Conversation {
  id: string
  caseId: string
  title: string
  updatedLabel: string
  messages: Message[]
  storageAnswer: StorageSystem | 'unknown' | null
  ticket: TicketDraft | null
}
