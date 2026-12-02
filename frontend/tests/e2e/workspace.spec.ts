import AxeBuilder from '@axe-core/playwright'
import { test, expect } from '@playwright/test'
const composer = (page: import('@playwright/test').Page) => page.getByRole('textbox', { name: 'Ask a general question or about selected drives' })
async function navigation(page: import('@playwright/test').Page) {
  const button = page.getByRole('button', { name: 'Open navigation' })
  if (await button.isVisible()) await button.click()
  return page.getByRole('navigation', { name: 'Workspace' }).filter({ visible: true })
}
let runtimeErrors: string[] = []
test.beforeEach(async ({ page }) => {
  runtimeErrors = []
  page.on('pageerror', error => runtimeErrors.push(error.message))
  page.on('console', message => { if (message.type() === 'error') runtimeErrors.push(message.text()) })
  await page.goto('/workspace')
  await expect(page.getByRole('checkbox', { name: 'Select DEMO-MG07-01' })).toBeVisible()
})
test.afterEach(() => { expect(runtimeErrors).toEqual([]) })
test('general question, fixture source, new chat and history', async ({ page }) => {
  await composer(page).fill('What does a model flag mean?')
  await composer(page).press('Enter')
  await expect(page.getByRole('list', { name: 'Conversation' })).toContainText('General question · no drives attached')
  await expect(page.getByRole('heading', { name: 'What would you like to investigate?' })).toHaveCount(0)
  const source = page.getByRole('button', { name: 'Demo investigation guide — model flags' })
  await source.click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toContainText('A model flag indicates a saved threshold crossing.')
  await expect(dialog).toContainText('not backend evidence')
  await page.keyboard.press('Escape')
  await expect(source).toBeFocused()
  await (await navigation(page)).getByRole('button', { name: 'New chat', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'What would you like to investigate?' })).toBeVisible()
  await (await navigation(page)).getByRole('button', { name: /^What does a model flag mean/ }).click()
  await expect(page.getByRole('list', { name: 'Conversation' })).toContainText('uncalibrated score')
})
test('multi-select changes do not send and earlier context survives', async ({ page }) => {
  await page.getByRole('checkbox', { name: 'Select DEMO-MG07-01' }).check()
  await page.getByRole('button', { name: 'Choose drives', exact: true }).click()
  await page.getByRole('dialog').getByRole('checkbox', { name: 'Select DEMO-MG08-02' }).check()
  await page.getByRole('button', { name: 'Done', exact: true }).click()
  await expect(page.getByRole('list', { name: 'Conversation' })).toHaveCount(0)
  await expect(page.getByRole('heading', { name: 'New chat', exact: true })).toBeVisible()
  await composer(page).fill('Compare these drives')
  await composer(page).press('Enter')
  const messages = page.getByRole('list', { name: 'Conversation' })
  await expect(messages).toContainText('This comparison uses only the fixture flag statuses')
  await page.getByRole('button', { name: 'Remove DEMO-MG07-01' }).click()
  await page.getByRole('button', { name: 'Choose drives', exact: true }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByRole('checkbox', { name: 'Select DEMO-MG07-01' })).not.toBeChecked()
  await dialog.getByRole('checkbox', { name: 'Select DEMO-MG08-03' }).check()
  await dialog.getByRole('button', { name: 'Done', exact: true }).click()
  await expect(messages.locator('[aria-label="Message context"]').first()).toHaveText('DEMO-MG07-01 · 2026-05-15; DEMO-MG08-02 · 2026-05-15')
  await expect(messages.locator('li').filter({ hasText: 'You:' })).toHaveCount(1)
  await page.getByRole('button', { name: 'Demo investigation guide — model flags' }).click()
  await expect(page.getByRole('dialog')).toContainText('fixture-prediction-01-20260515')
  await expect(page.getByRole('dialog')).not.toContainText('fixture-prediction-03-20260515')
  await page.keyboard.press('Escape')
  await (await navigation(page)).getByRole('button', { name: 'New chat', exact: true }).click()
  await (await navigation(page)).getByRole('button', { name: /^Compare these drives/ }).click()
  await expect(page.getByRole('button', { name: 'Remove DEMO-MG08-03' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Remove DEMO-MG07-01' })).toHaveCount(0)
})
test('keyboard picker focus, composer and narrow layout', async ({ page }) => {
  const choose = page.getByRole('button', { name: 'Choose drives', exact: true })
  await choose.focus(); await page.keyboard.press('Enter')
  const dialog = page.getByRole('dialog')
  const first = dialog.getByRole('checkbox', { name: 'Select DEMO-MG07-01' })
  await expect(first).toBeFocused()
  await page.keyboard.press('Space'); await expect(first).toBeChecked()
  await page.keyboard.press('Tab')
  await expect(dialog.getByRole('checkbox', { name: 'Select DEMO-MG08-02' })).toBeFocused()
  await page.keyboard.press('Shift+Tab'); await page.keyboard.press('Shift+Tab')
  await expect(dialog.getByRole('button', { name: 'Close', exact: true })).toBeFocused()
  await page.keyboard.press('Escape'); await expect(choose).toBeFocused()
  await composer(page).focus(); await page.keyboard.type('first'); await page.keyboard.press('Shift+Enter'); await page.keyboard.type('second')
  await expect(composer(page)).toHaveValue('first\nsecond')
  await page.keyboard.press('Enter')
  await expect(page.getByRole('button', { name: 'Demo investigation guide — model flags' })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
  const box = await composer(page).boundingBox(); expect(box!.x).toBeGreaterThanOrEqual(0); expect(box!.x + box!.width).toBeLessThanOrEqual(page.viewportSize()!.width)
})

test('accessible controls and dialogs; removing a chip retains keyboard focus', async ({ page }, testInfo) => {
  if (testInfo.project.name === 'mobile') await page.setViewportSize({ width: 320, height: 800 })
  const audit = async () => {
    const dialog = page.getByRole('dialog')
    if (await dialog.isVisible()) {
      await expect(dialog).not.toHaveAttribute('data-starting-style', '')
      await dialog.evaluate(el => Promise.all(el.getAnimations({ subtree: true }).map(a => a.finished)))
    }
    expect((await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa']).analyze()).violations).toEqual([])
  }
  await audit()
  await page.screenshot({ path: testInfo.outputPath('empty-chat.png') })
  await page.getByRole('checkbox', { name: 'Select DEMO-MG07-01' }).check()
  await page.getByRole('button', { name: 'Choose drives', exact: true }).click()
  await page.getByRole('dialog').getByRole('checkbox', { name: 'Select DEMO-MG08-02' }).check()
  await page.getByRole('button', { name: 'Done', exact: true }).click()
  await audit()
  const remove = page.getByRole('button', { name: 'Remove DEMO-MG07-01' })
  await remove.focus(); await page.keyboard.press('Enter')
  await expect(page.getByRole('button', { name: 'Remove DEMO-MG08-02' })).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(page.getByRole('button', { name: 'Choose drives', exact: true })).toBeFocused()
  await page.keyboard.press('Enter')
  await audit()
  const heading = await page.getByRole('dialog').getByRole('heading').boundingBox()
  const close = await page.getByRole('dialog').getByRole('button', { name: 'Close', exact: true }).boundingBox()
  expect(heading!.y).toBeGreaterThanOrEqual(close!.y + close!.height)
  await page.screenshot({ path: testInfo.outputPath('picker.png') })
  expect(await page.getByRole('dialog').evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true)
  await page.keyboard.press('Escape')
  await composer(page).fill('Inspect a source')
  await composer(page).press('Enter')
  await page.getByRole('button', { name: /Demo investigation guide/ }).click()
  await audit()
  expect(await page.getByRole('dialog').evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true)
  await page.screenshot({ path: testInfo.outputPath('source.png') })
})


test('long conversations scroll inside the message pane without moving the page or composer', async ({ page }) => {
  const header = page.locator('main > header')
  // Catch ancestor-scrolling regressions as well as visible page overflow.
  await page.evaluate(() => {
    const original = Element.prototype.scrollIntoView
    const state = window as typeof window & { conversationAncestorScrolls: number }
    state.conversationAncestorScrolls = 0
    Element.prototype.scrollIntoView = function (options) {
      if (this.closest('[aria-label="Conversation"]')) state.conversationAncestorScrolls++
      return original.call(this, options)
    }
  })
  const question = Array.from({ length: 45 }, (_, i) => `SMART observation ${i}: compare the stored values and their limits.`).join('\n\n')
  await composer(page).fill(question)
  await composer(page).press('Enter')
  await expect(page.locator('li[data-role="assistant"][data-status="done"]')).toBeVisible()
  await expect(page.getByRole('group', { name: 'Workspace mode' })).toHaveCount(0)
  const initialHeader = await header.boundingBox()
  const pane = page.getByTestId('chat-scroll')
  await expect.poll(() => pane.evaluate(el => el.scrollHeight - el.clientHeight)).toBeGreaterThan(500)
  await expect.poll(() => pane.evaluate(el => Math.abs(el.scrollHeight - el.clientHeight - el.scrollTop))).toBeLessThanOrEqual(2)
  const assertContained = async () => {
    expect(await page.evaluate(() => ({
      pageScroll: window.scrollY,
      extraHeight: document.documentElement.scrollHeight - document.documentElement.clientHeight,
      ancestorScrolls: (window as typeof window & { conversationAncestorScrolls: number }).conversationAncestorScrolls,
    }))).toEqual({ pageScroll: 0, extraHeight: 0, ancestorScrolls: 0 })
    const input = await composer(page).boundingBox()
    expect(input!.y).toBeGreaterThan(0)
    expect(input!.y + input!.height).toBeLessThanOrEqual(page.viewportSize()!.height)
    expect((await header.boundingBox())!.y).toBe(initialHeader!.y)
  }
  await assertContained()
  await pane.hover()
  await page.mouse.wheel(0, 10000)
  await assertContained()
  await pane.evaluate(el => { el.scrollTop = 0 })
  await expect.poll(() => pane.evaluate(el => el.scrollTop)).toBe(0)
  await page.mouse.wheel(0, -10000)
  await assertContained()
  // Reopening a long saved chat and a shorter viewport must not expose page space.
  await (await navigation(page)).getByRole('button', { name: 'New chat', exact: true }).click()
  await (await navigation(page)).getByRole('button', { name: /^SMART observation 0:/ }).click()
  await expect.poll(() => pane.evaluate(el => Math.abs(el.scrollHeight - el.clientHeight - el.scrollTop))).toBeLessThanOrEqual(2)
  await page.setViewportSize({ width: page.viewportSize()!.width, height: 600 })
  await assertContained()
  await (await navigation(page)).getByRole('link', { name: 'Documentation', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Using DrivePulse', exact: true })).toBeVisible()
  // Confinement belongs only to the workspace; document pages still scroll normally.
  expect(await page.evaluate(() => document.documentElement.scrollHeight > innerHeight)).toBe(true)
  await page.evaluate(() => window.scrollTo({ top: document.documentElement.scrollHeight, behavior: 'instant' }))
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(0)
})


test('new-chat introduction stays contained without scrolling at normal and short heights', async ({ page }) => {
  const width = page.viewportSize()!.width
  await page.getByRole('button', { name: 'Choose drives', exact: true }).click()
  const picker = page.getByRole('dialog')
  for (let i = 0; i < 3; i++) await picker.getByRole('checkbox').nth(i).check()
  await picker.getByRole('button', { name: 'Done', exact: true }).click()
  await expect(page.getByRole('group', { name: 'Selected drives' }).getByRole('button')).toHaveCount(3)
  for (const height of [page.viewportSize()!.height, 600]) {
    await page.setViewportSize({ width, height })
    const pane = page.getByTestId('chat-scroll')
    const heading = page.getByRole('heading', { name: 'What would you like to investigate?', exact: true })
    await expect(heading).toBeVisible()
    await expect(page.getByRole('button', { name: 'Choose drives', exact: true })).toBeEnabled()
    const before = await heading.boundingBox(), bounds = await pane.boundingBox()
    const welcome = await page.getByTestId('research-empty').boundingBox()
    expect(welcome!.y).toBeGreaterThanOrEqual(bounds!.y)
    expect(welcome!.y + welcome!.height).toBeLessThanOrEqual(bounds!.y + bounds!.height + 1)
    await pane.hover(); await page.mouse.wheel(0, 1000)
    expect(await pane.evaluate(el => ({ top: el.scrollTop, overflow: el.scrollHeight - el.clientHeight }))).toEqual({ top: 0, overflow: 0 })
    expect(await page.evaluate(() => window.scrollY)).toBe(0)
    expect((await heading.boundingBox())!.y).toBe(before!.y)
  }
})
