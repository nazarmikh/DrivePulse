export interface DriveContext {
  driveId: string
  serial: string
  model: 'TOSHIBA MG07ACA14TA' | 'TOSHIBA MG08ACA16TA'
  predictionDate: string
  predictionId: string
  snapshotId: string
}
export interface DemoDrive extends DriveContext { flagged: boolean }
export interface SourceReference { id: string; title: string; excerpt: string; context: DriveContext[] }
export interface Message {
  id: string
  role: 'user' | 'assistant'
  text: string
  context: DriveContext[]
  sources: SourceReference[]
  status?: 'loading' | 'done' | 'error'
}
export interface Conversation { id: string; title: string; updatedLabel: string; messages: Message[]; selectedContext: DriveContext[] }
export interface ChatRequest { text: string; context: DriveContext[]; history: Message[] }
export interface ChatResponse { text: string; sources: SourceReference[] }
export interface FrontendChatService {
  listDrives(): readonly DemoDrive[]
  submit(request: ChatRequest): Promise<ChatResponse>
}
