import { test as base, expect } from '@playwright/test'
import { spawn, execFileSync, type ChildProcess } from 'node:child_process'
import fs from 'node:fs'
import path from 'node:path'
import AxeBuilder from '@axe-core/playwright'
import { createHash } from 'node:crypto'

const apiPort = Number(process.env.DRIVEPULSE_HTTP_TEST_API_PORT || 8188)
const api = `http://127.0.0.1:${apiPort}`
const sample = { json_format_version: [1, 0], smartctl: { version: [7, 5], exit_status: 0 }, device: { protocol: 'ATA' },
  model_name: 'EXAMPLE-HDD', serial_number: 'SANITIZED-001', firmware_version: 'F1', rotation_rate: 7200,
  local_time: { time_t: 1796119200 }, smart_status: { passed: true },
  ata_smart_attributes: { table: [{ id: 197, name: 'Current_Pending_Sector', value: 100, worst: 100, thresh: 0, raw: { value: 0, string: '0' } }] } }
const test = base.extend<{ scenario: string; backend: void }>({
  scenario: ['normal', { option: true }],
  backend: [async ({ scenario }, use) => {
    if (!process.env.DRIVEPULSE_TEST_DATABASE_URL) throw new Error('Disposable PostgreSQL required')
    fs.mkdirSync('test-results', { recursive: true }); const output = fs.openSync('test-results/upload-server.log', 'a')
    const child: ChildProcess = spawn(process.env.DRIVEPULSE_HTTP_TEST_PYTHON || 'python', [path.resolve('../backend/scripts/uploaded_browser_server.py'), scenario], { stdio: ['ignore', output, output], windowsHide: true })
    try { await expect.poll(async () => { try { return (await fetch(api + '/uploads/configuration')).status } catch { return 0 } }, { timeout: 90000 }).toBe(200); await use() }
    finally { if (child.exitCode === null && child.signalCode === null) { if (process.platform === 'win32') execFileSync('taskkill', ['/PID', String(child.pid), '/T', '/F'], { stdio: 'ignore' }); else child.kill() }; fs.closeSync(output) }
  }, { auto: true, timeout: 120000 }],
})

test('upload preview, confirmation, streaming, sources, reopening and separate research mode', async ({ page }) => {
  await page.goto('/uploads')
  await expect(page.getByRole('heading', { name: 'Your HDD reports' })).toBeVisible()
  const original = Buffer.concat([Buffer.from([0xef, 0xbb, 0xbf]), Buffer.from(JSON.stringify(sample))])
  const [chooser] = await Promise.all([page.waitForEvent('filechooser', { timeout: 10000 }), page.getByTestId('uploaded-composer').getByRole('button', { name: 'Upload report', exact: true }).click()])
  await chooser.setFiles({ name: 'hdd.json', mimeType: 'application/json', buffer: original })
  await expect(page.getByRole('button', { name: 'Upload report', exact: true })).toHaveCount(1)
  await expect(page.getByRole('region', { name: 'Report preview' })).toContainText('EXAMPLE-HDD')
  expect((await (await page.request.get(api + '/uploads/reports')).json()).items).toHaveLength(0)
  await page.getByRole('button', { name: 'Confirm import' }).click()
  await expect(page.getByRole('region', { name: 'Report preview' })).toHaveCount(0)
  await expect(page.getByRole('checkbox')).toBeChecked()
  const imported = (await (await page.request.get(api + '/uploads/reports')).json()).items
  expect(imported[0].sha256).toBe(createHash('sha256').update(original).digest('hex'))
  expect(imported[0].label).toBe('hdd.json')
  await page.getByRole('textbox', { name: 'Ask about uploaded reports' }).fill('What does my report contain?')
  await page.getByRole('button', { name: 'Send message', exact: true }).click()
  await expect(page.locator('[data-attempt-status=completed]')).toHaveCount(1)
  await expect(page.getByLabel('Uploaded conversation', { exact: true })).toContainText('Scripted test response')
  await expect(page.locator('[data-attempt-status=completed] p').first()).toHaveCSS('font-size', '15px')
  const saved = page.url()
  expect(new URL(saved).pathname).toBe('/workspace')
  expect(new URL(saved).searchParams.get('mode')).toBe('uploads')
  await page.goto('/uploads?chat=' + new URL(saved).searchParams.get('chat'))
  await expect(page).toHaveURL(saved)
  await expect(page.locator('[data-attempt-status=completed]')).toHaveCount(1)
  await page.getByRole('button', { name: 'Uploaded report · hdd.json' }).click()
  await expect(page.getByRole('dialog')).toContainText('Current_Pending_Sector')
  await page.getByRole('button', { name: 'Close', exact: true }).click()
  await page.route('**/uploads/reports?offset=0', route => route.fulfill({ json: { items: [], next_offset: 30 } }))
  await page.reload(); await expect(page.locator('[data-attempt-status=completed]')).toHaveCount(1)
  await expect(page.getByRole('group', { name: 'Selected reports', exact: true })).toContainText('hdd.json')
  await page.unroute('**/uploads/reports?offset=0')
  await expect(page.getByRole('group', { name: 'Workspace mode' })).toHaveCount(0)
  await page.getByRole('button', { name: /^Research-only chat Saved locally/ }).click()
  await expect(page.getByLabel('Uploaded conversation', { exact: true }).filter({ visible: true })).toHaveCount(0)
  await expect(page.getByRole('button', { name: /^What does my report contain\? Saved locally/ })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Upload report', exact: true })).toHaveCount(0)
  await page.getByRole('button', { name: 'Your HDD reports', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Your HDD reports', exact: true })).toBeVisible()
  await expect(page.getByRole('group', { name: 'Workspace mode' })).toBeVisible()
  await expect(page.locator('[data-attempt-status=completed]').filter({ visible: true })).toHaveCount(0)
  await page.getByRole('button', { name: /^What does my report contain\? Saved locally/ }).click()
  await expect(page.locator('[data-attempt-status=completed]').filter({ visible: true })).toHaveCount(1)
  await expect(page.getByRole('group', { name: 'Workspace mode' })).toHaveCount(0)
  await expect(page).toHaveURL(saved)
  await page.screenshot({ path: 'test-results/http/uploaded-desktop.png', fullPage: true })
  const results = await new AxeBuilder({ page }).analyze(); expect(results.violations).toEqual([])
})

test('clear rejection, partial preview and mobile bounded layout', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 }); await page.goto('/uploads')
  const [chooser] = await Promise.all([page.waitForEvent('filechooser', { timeout: 10000 }), page.getByTestId('uploaded-composer').getByRole('button', { name: 'Upload report', exact: true }).click()])
  await chooser.setFiles({ name: 'bad.json', mimeType: 'application/json', buffer: Buffer.from('{}') })
  await expect(page.locator('p[role=alert]')).toContainText('Expected a smartctl JSON report')
  const partial = { ...sample, model_name: null, serial_number: null, local_time: null, rotation_rate: undefined }
  await page.getByLabel('Upload smartctl JSON report').setInputFiles({ name: 'partial.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(partial)) })
  await expect(page.getByText('Observation time unknown', { exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Confirm import' })).toBeDisabled()
  await page.getByLabel('Exact model', { exact: true }).fill('EXAMPLE-HDD')
  await page.getByLabel('Optional report label', { exact: true }).fill('  Spare drive  ')
  await page.getByLabel('I confirm this report is from a rotating HDD').check()
  await page.getByRole('button', { name: 'Confirm import' }).click()
  await expect(page.getByRole('region', { name: 'Report preview' })).toHaveCount(0)
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
  await expect(page.getByRole('group', { name: 'Selected reports', exact: true })).toContainText('Spare drive')
  expect((await (await page.request.get(api + '/uploads/reports')).json()).items[0].label).toBe('Spare drive')
  await page.screenshot({ path: 'test-results/http/uploaded-mobile.png', fullPage: true })
  const results = await new AxeBuilder({ page }).analyze(); expect(results.violations).toEqual([])
})

test.describe('explicit stop and retry', () => {
  test.use({ scenario: 'slow' })
  test('switching modes does not stop; Stop is explicit', async ({ page }) => {
    const response = await page.request.post(api + '/uploads/reports?confirmed=true', { data: sample })
    expect(response.status()).toBe(201)
    await page.goto('/uploads'); await page.getByRole('checkbox').check()
    await page.getByRole('textbox', { name: 'Ask about uploaded reports' }).fill('Explain this report')
    await page.getByRole('button', { name: 'Send message', exact: true }).click()
    await expect(page.getByRole('button', { name: 'Stop response' })).toBeVisible()
    const saved = page.url()
    await expect(page.getByRole('group', { name: 'Workspace mode' })).toHaveCount(0)
    await page.getByRole('button', { name: /^Research-only chat Saved locally/ }).click()
    await expect(page.getByRole('button', { name: 'Choose drives', exact: true })).toBeVisible()
    await page.getByRole('button', { name: /^Explain this report Saved locally/ }).click()
    await expect(page.getByRole('button', { name: 'Stop response' })).toBeVisible()
    await expect(page).toHaveURL(saved)
    await page.reload()
    await expect(page.getByRole('button', { name: 'Stop response' })).toBeVisible()
    await page.getByRole('button', { name: 'Stop response' }).click()
    await expect(page.locator('[data-attempt-status=stopped]')).toHaveCount(1)
    await page.getByRole('button', { name: 'Retry response' }).click()
    await expect(page.getByRole('button', { name: 'Stop response' })).toBeVisible()
    await page.getByRole('button', { name: 'Stop response' }).click()
    await expect(page).toHaveURL(saved)
    await expect(page.locator('[data-attempt-status=stopped]')).toHaveCount(2)
  })
})

test('one page preserves independent chats, drafts and selections with keyboard and history navigation', async ({ page }) => {
  expect((await page.request.post(api + '/uploads/reports?confirmed=true', { data: sample })).status()).toBe(201)
  await page.goto('/workspace')
  await page.getByRole('button', { name: /^Research-only chat Saved locally/ }).click()
  await expect(page.getByRole('heading', { name: 'Research-only chat', exact: true })).toBeVisible()
  const researchUrl = page.url()
  const researchDraft = page.getByRole('textbox', { name: 'Ask a general question or about selected drives' })
  await researchDraft.fill('Keep this research draft')
  await page.getByRole('button', { name: 'Your HDD reports', exact: true }).press('Enter')
  await expect(page).toHaveURL(/\/workspace\?mode=uploads$/)
  await expect(page.getByRole('button', { name: 'Your HDD reports', exact: true })).toHaveAttribute('aria-pressed', 'true')
  await expect(page.getByRole('button', { name: /^Research-only chat Saved locally/ })).toBeVisible()
  await page.getByRole('checkbox').check()
  const uploadDraft = page.getByRole('textbox', { name: 'Ask about uploaded reports' })
  await uploadDraft.fill('Keep this uploaded-report draft')
  await page.getByRole('button', { name: 'Research dataset', exact: true }).press('Space')
  await expect(page).toHaveURL(researchUrl)
  await expect(researchDraft).toHaveValue('Keep this research draft')
  await expect(page.getByRole('button', { name: 'Research dataset', exact: true })).toBeFocused()
  await page.goBack()
  await expect(uploadDraft).toHaveValue('Keep this uploaded-report draft')
  await expect(page.getByRole('checkbox')).toBeChecked()
  await page.goForward()
  await expect(page).toHaveURL(researchUrl)
  await expect(researchDraft).toHaveValue('Keep this research draft')
  await expect(page.getByRole('heading', { name: 'Research-only chat', exact: true })).toBeVisible()
  expect(new URL(page.url()).pathname).toBe('/workspace')
  await researchDraft.fill('Explain the available evidence')
  await page.getByRole('button', { name: 'Send message', exact: true }).click()
  await expect(page.getByRole('group', { name: 'Workspace mode' })).toHaveCount(0)
  await expect(page.getByLabel('Conversation').locator('li[data-role=assistant]')).toHaveAttribute('data-status', 'done')
  await expect(page.getByLabel('Conversation').locator('li[data-role=assistant] p').first()).toHaveCSS('font-size', '15px')
  await page.reload()
  await expect(page.getByLabel('Conversation').locator('li[data-role=assistant]')).toHaveAttribute('data-status', 'done')
  await expect(page.getByLabel('Conversation').locator('li[data-role=assistant] p').first()).toHaveCSS('font-size', '15px')
  await expect(page.getByRole('group', { name: 'Workspace mode' })).toHaveCount(0)
  await page.getByRole('button', { name: 'New chat', exact: true }).click()
  await expect(page.getByRole('group', { name: 'Workspace mode' })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollHeight <= window.innerHeight)).toBe(true)
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([])
})

for (const viewport of [{ width: 1280, height: 900 }, { width: 360, height: 800 }]) {
  test(`shared history opens and deletes the correct mode at ${viewport.width}px`, async ({ page }) => {
    await page.setViewportSize(viewport)
    const response = await page.request.post(api + '/uploads/conversations', { data: { title: 'Uploaded saved conversation' } })
    expect(response.status()).toBe(201)
    const uploaded = await response.json()
    const research = (await (await page.request.get(api + '/conversations')).json()).find((c: { title: string }) => c.title === 'Research-only chat')
    await page.goto('/workspace')
    const openNavigation = async () => {
      const menu = page.getByRole('button', { name: 'Open navigation', exact: true })
      if (viewport.width < 1024) await menu.click()
    }
    await openNavigation()
    await page.getByRole('button', { name: /^Uploaded saved conversation Saved locally/ }).click()
    await expect(page.getByRole('heading', { name: 'Uploaded saved conversation', exact: true })).toBeVisible()
    await expect(page).toHaveURL(new RegExp('mode=uploads&chat=' + uploaded.id))
    await expect(page.getByTestId('uploaded-composer').getByRole('button', { name: 'Upload report', exact: true })).toBeVisible()
    const switchRect = await page.getByRole('group', { name: 'Workspace mode' }).boundingBox()
    const mainRect = await page.getByRole('main').boundingBox()
    expect(Math.abs(switchRect!.x + switchRect!.width / 2 - mainRect!.x - mainRect!.width / 2)).toBeLessThan(2)
    await openNavigation()
    await page.getByRole('button', { name: /^Research-only chat Saved locally/ }).click()
    await expect(page.getByRole('heading', { name: 'Research-only chat', exact: true })).toBeVisible()
    await expect(page.getByRole('button', { name: 'Upload report', exact: true })).toHaveCount(0)
    await openNavigation()
    await page.getByRole('button', { name: 'Chat actions: Uploaded saved conversation', exact: true }).click()
    await page.getByRole('menuitem', { name: 'Delete', exact: true }).click()
    await expect(page.getByRole('button', { name: /^Uploaded saved conversation Saved locally/ })).toHaveCount(0)
    expect((await page.request.get(api + '/uploads/conversations/' + uploaded.id)).status()).toBe(404)
    expect((await page.request.get(api + '/conversations/' + research.id)).status()).toBe(200)
    await page.getByRole('button', { name: 'Chat actions: Research-only chat', exact: true }).click()
    await page.getByRole('menuitem', { name: 'Delete', exact: true }).click()
    await expect(page.getByRole('heading', { name: 'New chat', exact: true })).toBeVisible()
    expect((await page.request.get(api + '/conversations/' + research.id)).status()).toBe(404)
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
    expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([])
  })
}


for (const viewport of [{ width: 1280, height: 900 }, { width: 360, height: 800 }]) {
  test(`research and uploaded composers share layout and typography at ${viewport.width}px`, async ({ page }) => {
    await page.setViewportSize(viewport); await page.goto('/workspace')
    await expect(page.getByRole('button', { name: 'Choose drives', exact: true })).toBeEnabled()
    const measure = async (testId: string) => {
      const form = page.getByTestId(testId), field = form.getByRole('textbox')
      await expect(field).toHaveAttribute('placeholder', 'Ask a question...')
      const idleSend = form.getByRole('button', { name: 'Send message', exact: true })
      await expect(idleSend).toBeDisabled()
      const idleButton = await idleSend.evaluate(el => { const s = getComputedStyle(el); return { background: s.backgroundColor, color: s.color, width: s.width, height: s.height } })
      await field.fill('A short unsent draft')
      const fieldStyle = await field.evaluate(el => { const s = getComputedStyle(el); return { font: s.fontSize, line: s.lineHeight, top: s.paddingTop, bottom: s.paddingBottom } })
      const send = form.getByRole('button', { name: 'Send message', exact: true })
      await expect(send).toBeEnabled()
      await send.evaluate(async el => {
        // Compare settled colors, not different frames of the enabled-state transition.
        await new Promise<void>(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve())))
        await Promise.all(el.getAnimations().map(animation => animation.finished.catch(() => {})))
      })
      const button = await send.evaluate(el => { const s = getComputedStyle(el); return { background: s.backgroundColor, color: s.color, width: s.width, height: s.height } })
      const banner = page.getByTestId('provider-banner').filter({ visible: true })
      const header = page.locator('main > header').filter({ visible: true })
      return { form: (await form.boundingBox())!, fieldStyle, button, idleButton, banner: (await banner.boundingBox())!, copy: await banner.innerText(), header: (await header.boundingBox())! }
    }
    const research = await measure('chat-composer')
    await page.getByRole('button', { name: 'Your HDD reports', exact: true }).click()
    await expect(page.getByRole('group', { name: 'Workspace mode' })).toBeVisible()
    const uploaded = await measure('uploaded-composer')
    expect(uploaded.fieldStyle).toEqual(research.fieldStyle)
    expect(uploaded.button).toEqual(research.button)
    expect(uploaded.idleButton).toEqual(research.idleButton)
    expect(uploaded.copy).toBe(research.copy)
    for (const key of ['x', 'y', 'width', 'height'] as const) {
      expect(Math.abs(uploaded.form[key] - research.form[key]), 'composer ' + key).toBeLessThanOrEqual(1)
      expect(Math.abs(uploaded.banner[key] - research.banner[key]), 'banner ' + key).toBeLessThanOrEqual(1)
    }
    expect(uploaded.header.height).toBe(research.header.height)
    await expect(page.getByTestId('uploaded-composer').getByRole('button', { name: 'Upload report', exact: true })).toBeVisible()
    await page.screenshot({ path: `test-results/http/consistent-uploaded-${viewport.width}.png`, fullPage: true })
  })
}


test('shows the provisional title and updates the header and sidebar after the answer', async ({ page }) => {
  const question = 'Can you help me figure out whether the temperature changed after I moved this drive into a different bay yesterday?'
  let generated = false
  await page.route('**/uploads/conversations', async route => {
    if (route.request().method() !== 'GET') return route.continue()
    const response = await route.fetch()
    const rows = await response.json() as { title: string; title_pending?: boolean }[]
    const chats = rows.map(row => ({ ...row, title_pending: !generated,
      title: generated ? 'Temperature after the bay move' : row.title }))
    await route.fulfill({ response, json: chats })
  })
  await page.goto('/workspace?mode=uploads')
  await page.getByRole('textbox', { name: 'Ask about uploaded reports' }).fill(question)
  await page.getByRole('button', { name: 'Send message', exact: true }).click()
  await expect(page.getByRole('heading', { name: /^Can you help.*…$/ })).toBeVisible()
  await expect(page.locator('[data-attempt-status=completed]')).toHaveCount(1)
  generated = true
  await expect(page.getByRole('heading', { name: 'Temperature after the bay move' })).toBeVisible()
  await expect(page.getByRole('button', { name: /^Temperature after the bay move Saved locally/ })).toBeVisible()
})
