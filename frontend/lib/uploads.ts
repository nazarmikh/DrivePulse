export type Report = { report_id: string; drive_id: string; sha256: string; label: string; drive_label?: string; model: string; serial: string | null; firmware: string | null; observed_at: string | null; available_attribute_ids: number[]; warnings: string[] }
export type Preview = { model: string | null; family: string | null; firmware: string | null; serial: string | null; observed_at: string | null; attribute_count: number; log_sections: string[]; warnings: string[]; media_confirm_required: boolean }
export type Source = { kind: string; title: string; [key: string]: unknown }
export type Attempt = { id: string; text: string; status: string; attempt_number: number; sources: Source[]; stop_reason: string | null }
export type Chat = { id: string; title: string; messages?: { id: string; request_id?: string; text: string; context: { report_id: string; label: string; observed_at: string | null }[]; attempts: Attempt[] }[] }
export const mode = process.env.NEXT_PUBLIC_DRIVEPULSE_PROVIDER || 'scripted'
const base = (process.env.NEXT_PUBLIC_DRIVEPULSE_API_URL || 'http://127.0.0.1:8000') + '/uploads'
export async function uploadRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(base + path, { ...init, cache: 'no-store', headers: { 'Content-Type': 'application/json', 'X-DrivePulse-Mode': mode, ...init.headers } })
  if (!response.ok) { const data = await response.json().catch(() => ({})); throw new Error(data.error?.message || `Request failed (${response.status})`) }
  return response.status === 204 ? undefined as T : response.json()
}
export const currentAttempt = (chat: Chat | null) => chat?.messages?.flatMap(m => m.attempts).findLast(a => ['queued', 'running'].includes(a.status))

export async function watchUpload(chatId: string, attempt: Attempt, signal: AbortSignal, update: (a: Attempt) => void, refresh: () => Promise<void>, connection: (v: string) => void) {
  let cursor = 0, value: Attempt = { ...attempt, text: '', sources: [] }
  while (!signal.aborted) {
    try {
      const response = await fetch(`${base}/attempts/${attempt.id}/events?after=${cursor}`, { signal, cache: 'no-store', headers: { 'X-DrivePulse-Mode': mode } })
      if (!response.ok || !response.body) throw new Error('Stream unavailable')
      connection(''); const reader = response.body.getReader(), decoder = new TextDecoder(); let buffer = '', terminal = false
      try {
        while (!signal.aborted) {
          const part = await reader.read(); if (part.done) break
          buffer += decoder.decode(part.value, { stream: true }).replace(/\r\n/g, '\n')
          let boundary: number
          while ((boundary = buffer.indexOf('\n\n')) >= 0) {
            const frame = buffer.slice(0, boundary); buffer = buffer.slice(boundary + 2)
            const lines = frame.split('\n'), event = lines.find(l => l.startsWith('event:'))?.slice(6).trim()
            const seq = Number(lines.find(l => l.startsWith('id:'))?.slice(3) || 0)
            const payload = lines.filter(l => l.startsWith('data:')).map(l => l.slice(5).trimStart()).join('\n')
            if (!payload) continue
            if (['terminal', 'snapshot', 'deleted'].includes(event || '')) { terminal = true; break }
            if (seq <= cursor) continue
            const data = JSON.parse(payload)
            if (event === 'text_reset') value = { ...value, text: '' }
            if (event === 'text_delta') value = { ...value, text: value.text + data.text }
            if (event === 'citation') value = { ...value, sources: [...value.sources, data] }
            cursor = seq; update(value)
          }
          if (terminal) break
        }
      } finally { await reader.cancel().catch(() => {}); reader.releaseLock() }
      if (terminal) { if (!signal.aborted) await refresh(); return }
    } catch { if (signal.aborted) return; connection('Connection interrupted. Reconnecting without sending another message.') }
    await new Promise(resolve => setTimeout(resolve, 400))
  }
}
