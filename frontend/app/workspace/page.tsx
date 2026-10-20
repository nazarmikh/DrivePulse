import type { Metadata } from 'next'
import { WorkspaceApp } from '@/components/workspace/workspace-app'

export const metadata: Metadata = {
  title: 'Workspace',
  description: 'Inspect stored historical drive evidence in a local scripted chat.',
}

export default function WorkspacePage() {
  return <WorkspaceApp />
}
