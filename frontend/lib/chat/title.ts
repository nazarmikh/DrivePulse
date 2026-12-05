export function provisionalChatTitle(question: string): string {
  const compact = question.trim().replace(/\s+/gu, ' ')
  const limit = 64
  if (compact.length <= limit) return compact || 'New chat'
  const prefix = compact.slice(0, limit - 1).replace(/[\uD800-\uDBFF]$/u, '')
  const boundary = prefix.lastIndexOf(' ')
  return (boundary >= 32 ? prefix.slice(0, boundary) : prefix) + '…'
}
