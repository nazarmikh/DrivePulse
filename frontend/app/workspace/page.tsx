import type { Metadata } from 'next'
import { WorkspaceApp } from '@/components/workspace/workspace-app'

export const metadata: Metadata = {
  title: 'Workspace',
  description: 'Investigate a historical drive warning and prepare a reviewed maintenance ticket.',
}

export default function WorkspacePage() {
  return <WorkspaceApp />
}
