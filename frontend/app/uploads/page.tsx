import { redirect } from 'next/navigation'

export default async function UploadedReportsPage({ searchParams }: {
  searchParams: Promise<{ chat?: string | string[] }>
}) {
  const { chat } = await searchParams
  const query = new URLSearchParams({ mode: 'uploads' })
  if (typeof chat === 'string') query.set('chat', chat)
  redirect('/workspace?' + query.toString())
}
