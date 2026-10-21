export type WorkspacePalette = 'current' | 'slate' | 'teal' | 'indigo'

export function workspacePalette(value: string | string[] | undefined): WorkspacePalette {
  return value === 'slate' || value === 'teal' || value === 'indigo' ? value : 'current'
}

// Keep the preview choice in this tab's URL when opening, submitting or deleting chats.
export function workspaceLocation(href: string, chatId?: string): string {
  const url = new URL(href)
  if (chatId) url.searchParams.set('chat', chatId)
  else url.searchParams.delete('chat')
  return url.pathname + url.search + url.hash
}
