import type { Metadata } from 'next'
import { WorkspaceApp } from '@/components/workspace/workspace-app'

export const metadata: Metadata = {
  title: 'Workspace',
  description: 'Investigate stored historical HDD evidence through a chat workspace with live AI or scripted test responses.',
}

export default function WorkspacePage() {
  return <WorkspaceApp />
}
