export interface DriveContext {
  datasetId?: string
  driveId: string
  serial: string
  model: 'TOSHIBA MG07ACA14TA' | 'TOSHIBA MG08ACA16TA' | 'Historical reference'
  predictionDate: string
  predictionId: string
  snapshotId: string
}
export interface DemoDrive extends DriveContext { flagged: boolean | null }
export interface SourceReference { kind?: string; attemptId?: string; index?: number; id: string; title: string; excerpt: string; context: DriveContext[] }
export interface Message {
  id: string
  role: 'user' | 'assistant'
  text: string
  context: DriveContext[]
  sources: SourceReference[]
  attemptNumber?: number
  parentId?: string | null
  reason?: string
  status?: 'loading' | 'done' | 'error' | 'stopped' | 'incomplete' | 'interrupted'
}
export interface Conversation { persisted?: boolean; id: string; title: string; updatedLabel: string; messages: Message[]; selectedContext: DriveContext[] }
export interface ChatRequest { text: string; context: DriveContext[]; history: Message[] }
export interface ChatResponse { text: string; sources: SourceReference[] }
export interface FrontendChatService {
  listDrives(): readonly DemoDrive[]
  submit(request: ChatRequest): Promise<ChatResponse>
}
