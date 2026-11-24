import { test, expect } from '@playwright/experimental-ct-react'
import { MessageList } from '../../components/workspace/message-list'
import type { Message } from '../../lib/demo/types'

const message = (text: string, status: Message['status'] = 'done'): Message => ({
  id: 'markdown-answer', role: 'assistant', text, status, context: [], sources: [],
})
const comparison = `## Comparison

**Summary:** the examples share a signal, but differ in history.

- First observation
- Second observation

1. Review the recorded values.
2. Inspect the source.

| Drive | Example score | Observation |
| --- | ---: | --- |
| A | 0.9 | Stable |
| B | 0.8 | Changing |

Inline \`SMART 197\` is a measurement identifier.
`

test('assistant Markdown formats content while user text and trusted source actions remain intact', async ({ mount, page }) => {
  let inspected = false
  const source = { id: 'verified-source', title: 'Stored prediction', excerpt: 'Exact stored evidence', context: [] }
  const answer = { ...message(comparison), sources: [source] }
  const component = await mount(<MessageList messages={[{ ...message('**Keep user text literal**'), id: 'user', role: 'user' }, answer]} onCite={() => { inspected = true }} />)
  const user = page.locator('li[data-role=user]')
  await expect(user).toContainText('**Keep user text literal**'); await expect(user.locator('strong')).toHaveCount(0)
  await expect(component.getByRole('heading', { name: 'Comparison' })).toBeVisible()
  await expect(component.locator('strong')).toHaveText('Summary:')
  await expect(component.getByRole('table').getByRole('row')).toHaveCount(3)
  await expect(component.getByRole('cell', { name: '0.9', exact: true })).toBeVisible()
  await expect(component.locator('ul > li')).toHaveCount(2)
  await expect(component.locator('li[data-role=assistant] ol > li')).toHaveCount(2)
  await expect(component.locator('code')).toHaveText('SMART 197')
  await component.getByRole('button', { name: 'Stored prediction', exact: true }).click()
  await expect.poll(() => inspected).toBe(true)
})

test('partial Markdown streams finish correctly and render again from the same saved text', async ({ mount, page }) => {
  const component = await mount(<MessageList messages={[message('**Summ', 'loading')]} onCite={() => {}} />)
  await expect(component).toContainText('Summ')
  await expect(page.getByRole('status')).toHaveText('Preparing response')
  await component.update(<MessageList messages={[message(comparison, 'loading')]} onCite={() => {}} />)
  await expect(component.getByRole('table')).toBeVisible()
  await component.update(<MessageList messages={[message(comparison)]} onCite={() => {}} />)
  await expect(page.getByRole('status')).toHaveCount(0)
  await expect(component.locator('strong')).toHaveText('Summary:')
  await component.unmount()
  const reopened = await mount(<MessageList messages={[message(comparison)]} onCite={() => {}} />)
  await expect(reopened.getByRole('table').getByRole('row')).toHaveCount(3)
})

test('wide tables and code scroll within a message on mobile and remain keyboard accessible', async ({ mount, page }) => {
  await page.setViewportSize({ width: 360, height: 800 })
  const text = comparison + '\n\n```text\n' + 'measurement '.repeat(100) + '\n```'
  const component = await mount(<MessageList messages={[message(text)]} onCite={() => {}} />)
  const table = component.getByRole('region', { name: 'Scrollable answer table' })
  const code = component.getByRole('region', { name: 'Scrollable code block' })
  for (const region of [table, code]) {
    expect(await region.evaluate(el => el.scrollWidth > el.clientWidth)).toBe(true)
    await region.focus(); await expect(region).toBeFocused(); await page.keyboard.press('ArrowRight')
    await expect.poll(() => region.evaluate(el => el.scrollLeft)).toBeGreaterThan(0)
  }
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
})

test('untrusted HTML, unsafe links and images stay inert', async ({ mount, page }) => {
  const remote: string[] = []
  page.on('request', r => { if (r.url().includes('example.invalid')) remote.push(r.url()) })
  const text = `<script>window.markdownExecuted=true</script>
<img src="https://example.invalid/raw.png" onerror="window.markdownExecuted=true">

![Image not loaded](https://example.invalid/markdown.png)

[Unsafe](javascript:alert(1)) [Data](data:text/html;base64,abc) [Reference](https://example.com/docs)

\`<script>literal code</script>\``
  const component = await mount(<MessageList messages={[message(text)]} onCite={() => {}} />)
  await expect(component.locator('script, img, iframe')).toHaveCount(0)
  await expect(component.getByRole('link')).toHaveCount(1)
  await expect(component.getByRole('link', { name: 'Reference' })).toHaveAttribute('rel', 'noopener noreferrer')
  await expect(component.locator('code')).toHaveText('<script>literal code</script>')
  expect(await page.evaluate(() => (window as Window & { markdownExecuted?: boolean }).markdownExecuted)).toBeUndefined()
  expect(remote).toEqual([])
})
