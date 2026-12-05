import type { WorkspaceMode } from '@/components/workspace/workspace-modes'

export type HistoryChat = { id: string; title: string; updated_at: string; title_pending?: boolean; workspace: WorkspaceMode }
const base = process.env.NEXT_PUBLIC_DRIVEPULSE_API_URL || 'http://127.0.0.1:8000'
const provider = process.env.NEXT_PUBLIC_DRIVEPULSE_PROVIDER || 'scripted'

async function request<T>(workspace: WorkspaceMode, suffix = '', method = 'GET'): Promise<T> {
  const response = await fetch(base + (workspace === 'uploads' ? '/uploads' : '') + '/conversations' + suffix, {
    method, cache: 'no-store', headers: { 'Content-Type': 'application/json', 'X-DrivePulse-Mode': provider },
  })
  if (!response.ok) {
    const body = await response.json().catch(() => ({}))
    throw new Error(body.error?.message || `Chat history unavailable (${response.status})`)
  }
  return response.status === 204 ? undefined as T : response.json()
}

export async function listHistory(workspace: WorkspaceMode): Promise<HistoryChat[]> {
  const rows = await request<Omit<HistoryChat, 'workspace'>[]>(workspace)
  return rows.map(row => ({ ...row, workspace }))
}
export async function deleteHistoryChat(chat: HistoryChat) {
  await request(chat.workspace, '/' + encodeURIComponent(chat.id), 'DELETE')
}
export const historyKey = (chat: Pick<HistoryChat, 'workspace' | 'id'>) => chat.workspace + ':' + chat.id
export const sortHistory = (rows: HistoryChat[]) => [...rows].sort((a, b) =>
  (Date.parse(b.updated_at) || 0) - (Date.parse(a.updated_at) || 0) || historyKey(a).localeCompare(historyKey(b)))
