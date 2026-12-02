import type { Metadata } from 'next'
import { WorkspaceShell } from '@/components/workspace/workspace-shell'

export const metadata: Metadata = {
  title: 'Workspace',
  description: 'Investigate stored historical HDD evidence through a chat workspace with live AI or scripted test responses.',
}

export default function WorkspacePage() {
  return <WorkspaceShell />
}
