import type { Metadata } from 'next'
import { workspacePalette } from '@/lib/workspace-palette'
import './palettes.css'
import { WorkspaceApp } from '@/components/workspace/workspace-app'

export const metadata: Metadata = {
  title: 'Workspace',
  description: 'Inspect stored historical drive evidence in a local scripted chat.',
}

export default async function WorkspacePage({ searchParams }: { searchParams: Promise<{ palette?: string | string[] }> }) {
  const palette = workspacePalette((await searchParams).palette)
  return <WorkspaceApp palette={palette} />
}
