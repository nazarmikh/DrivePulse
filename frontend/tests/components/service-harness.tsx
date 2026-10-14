import { useRef } from 'react'
import { WorkspaceApp } from '../../components/workspace/workspace-app'
import { fixtureChatService } from '../../lib/demo/fixtures'
import type { FrontendChatService } from '../../lib/demo/types'
export function ServiceHarness() {
  const calls = useRef(0)
  const rejectPending = useRef<(() => void) | null>(null)
  const service: FrontendChatService = {
    listDrives: fixtureChatService.listDrives,
    async submit(request) {
      calls.current++
      if (calls.current === 1) {
        await new Promise((_, reject) => {
          rejectPending.current = () => reject(new Error('Deliberate test service rejection'))
        })
      }
      return fixtureChatService.submit(request)
    },
  }
  return <><button style={{ position: 'fixed', top: 0, left: '40%', zIndex: 100 }} onClick={() => rejectPending.current?.()}>Reject pending test response</button><WorkspaceApp service={service} /></>
}
