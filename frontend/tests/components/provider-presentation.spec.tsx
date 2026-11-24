import { test, expect } from '@playwright/experimental-ct-react'
import { Composer } from '../../components/workspace/composer'
import { EmptyState } from '../../components/workspace/empty-state'
import type { ProviderMode } from '../../lib/chat/presentation'

for (const provider of ['fixture', 'scripted', 'anthropic'] as ProviderMode[]) {
  test(`${provider} keeps composer and evidence notices consistent`, async ({ mount }) => {
    const view = await mount(<div>
      <EmptyState drives={[]} selected={[]} onToggle={() => {}} provider={provider} />
      <Composer value="" busy={false} onChange={() => {}} onSend={() => {}} provider={provider} />
    </div>)
    if (provider === 'anthropic') {
      await expect(view.getByTestId('composer-provider')).toContainText('Live AI')
      await expect(view.getByTestId('evidence-notice')).toContainText('live AI provider')
      expect(await view.innerText()).not.toMatch(/scripted|no real LLM|invented frontend/i)
    } else if (provider === 'scripted') {
      await expect(view.getByTestId('composer-provider')).toContainText('no real LLM')
      await expect(view.getByTestId('evidence-notice')).toContainText('scripted test output')
      expect(await view.innerText()).not.toMatch(/paid API|live AI provider/i)
    } else {
      await expect(view.getByTestId('composer-provider')).toContainText('Frontend fixtures')
      await expect(view.getByTestId('evidence-notice')).toContainText('No backend connection')
    }
  })
}
