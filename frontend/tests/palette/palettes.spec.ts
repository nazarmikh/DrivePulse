import { test, expect, type Page } from '@playwright/test'
import AxeBuilder from '@axe-core/playwright'
import { workspaceLocation, workspacePalette } from '../../lib/workspace-palette'

const created = new Set<string>()
test.beforeEach(async ({ page }) => {
  page.on('response', async response => {
    if (response.request().method() === 'POST' && new URL(response.url()).pathname === '/conversations' && response.status() === 201) {
      const value = await response.json(); created.add(response.url() + '/' + value.id)
    }
  })
})
test.afterEach(async ({ request }) => {
  for (const url of created) {
    expect(new URL(url).hostname).toBe('127.0.0.1')
    const response = await request.delete(url, { headers: { 'X-DrivePulse-Mode': 'scripted' } })
    expect([204, 404]).toContain(response.status())
  }
  created.clear()
})

const colors = {
  current: { page: '#f7f6f2', text: '#303744', primary: '#565f9c', sidebar: null },
  slate: { page: '#f5f7fa', text: '#172033', primary: '#245bc7', sidebar: '#edf1f6' },
  teal: { page: '#f7f6f2', text: '#202925', primary: '#147568', sidebar: '#eeefe9' },
  indigo: { page: '#f7f7fb', text: '#252438', primary: '#6052ba', sidebar: '#eeeef6' },
} as const

async function contrast(page: Page) {
  await expect(page.locator('[data-slot=sheet-content][data-ending-style], [data-slot=sheet-content][data-starting-style]')).toHaveCount(0)
  await page.evaluate(() => Promise.all(document.getAnimations().filter(a => a.effect?.getComputedTiming().iterations !== Infinity).map(a => a.finished.catch(() => {}))))
  expect((await new AxeBuilder({ page }).withRules(['color-contrast']).analyze()).violations).toEqual([])
}
async function noOverflow(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBeTruthy()
}

test('URL defaults, independent tabs, unchanged current styles and no homepage/docs leakage', async ({ page, context }) => {
  expect(workspacePalette(undefined)).toBe('current')
  expect(workspacePalette('unknown')).toBe('current')
  expect(workspacePalette(['teal', 'indigo'])).toBe('current')
  expect(workspaceLocation('http://localhost/workspace?palette=teal&chat=old', 'new')).toBe('/workspace?palette=teal&chat=new')
  expect(workspaceLocation('http://localhost/workspace?palette=teal&chat=old')).toBe('/workspace?palette=teal')
  const style = () => page.locator('[data-workspace-palette]').evaluate(el => {
    const s = getComputedStyle(el), button = getComputedStyle(document.querySelector('form:has(textarea) button')!)
    return [s.backgroundColor, s.color, s.fontFamily, s.fontSize, button.borderRadius, button.padding]
  })
  await page.goto('/workspace'); await expect(page.getByRole('button', { name: 'Choose drives', exact: true })).toBeEnabled()
  const original = await style()
  for (const query of ['current', 'invalid', 'teal&palette=indigo']) {
    await page.goto('/workspace?palette=' + query)
    await expect(page.getByRole('button', { name: 'Choose drives', exact: true })).toBeEnabled()
    await expect(page.locator('[data-workspace-palette]')).toHaveAttribute('data-workspace-palette', 'current')
    expect(await style()).toEqual(original)
  }
  const tabs = []
  for (const [palette, value] of Object.entries(colors)) {
    const tab = await context.newPage(); tabs.push(tab)
    await tab.goto('/workspace?palette=' + palette)
    await expect(tab.locator('[data-workspace-palette]')).toHaveAttribute('data-workspace-palette', palette)
    expect(await tab.locator('body').evaluate(el => getComputedStyle(el).getPropertyValue('--primary').trim())).toBe(value.primary)
  }
  for (let i = 0; i < tabs.length; i++) {
    expect(await tabs[i].locator('[data-workspace-palette]').getAttribute('data-workspace-palette')).toBe(Object.keys(colors)[i])
    await tabs[i].close()
  }
  for (const route of ['/', '/docs']) {
    await page.goto(route + '?palette=teal')
    expect(await page.locator('body').evaluate(el => getComputedStyle(el).getPropertyValue('--primary').trim())).toBe(colors.current.primary)
    await expect(page.locator('[data-workspace-palette]')).toHaveCount(0)
  }
})

for (const [palette, color] of Object.entries(colors)) {
  test(`${palette}: stored chat, picker, portals, errors, keyboard and mobile`, async ({ page }, info) => {
    const errors: string[] = []; page.on('pageerror', e => errors.push(e.message))
    await page.goto('/workspace?palette=' + palette)
    const choose = page.getByRole('button', { name: 'Choose drives', exact: true })
    await expect(choose).toBeEnabled()
    await expect(page.getByRole('checkbox')).toHaveCount(3)
    await noOverflow(page); await contrast(page)
    await page.screenshot({ path: `test-results/palette/${palette}-${info.project.name}-empty.png` })
    await choose.focus(); await page.keyboard.press('Enter')
    const dialog = page.getByRole('dialog')
    await expect(dialog.getByRole('checkbox')).toHaveCount(20)
    expect(await dialog.evaluate(el => !el.closest('[data-workspace-palette]'))).toBeTruthy()
    expect(await dialog.evaluate(el => getComputedStyle(el).getPropertyValue('--primary').trim())).toBe(color.primary)
    await dialog.getByRole('combobox', { name: 'Saved flag' }).selectOption('false')
    await expect(dialog.locator('[data-model-flag=unflagged]').first()).toBeVisible()
    await dialog.getByRole('checkbox').first().check()
    if (palette !== 'current') {
      expect(await dialog.locator('[data-model-flag=unflagged]').first().evaluate(el => getComputedStyle(el).color)).not.toBe('rgb(61, 107, 85)')
    }
    await dialog.getByRole('combobox', { name: 'Saved flag' }).selectOption('true')
    await expect(dialog.locator('[data-model-flag=flagged]').first()).toBeVisible()
    await dialog.getByRole('checkbox').first().check()
    if (palette !== 'current') await expect(dialog.locator('[data-model-flag=flagged]').first()).toHaveCSS('color', 'rgb(128, 90, 29)')
    await contrast(page); await noOverflow(page)
    await page.screenshot({ path: `test-results/palette/${palette}-${info.project.name}-picker.png` })
    await page.keyboard.press('Escape'); await expect(choose).toBeFocused()
    await expect(page.getByRole('group', { name: 'Selected drives' }).getByRole('button')).toHaveCount(2)
    const composer = page.getByRole('textbox', { name: 'Ask a general question or about selected drives' })
    await composer.focus()
    if (palette !== 'current') await expect(composer).toHaveCSS('outline-style', 'solid')
    await composer.fill(`Palette ${palette} comparison preview`)
    await page.getByRole('button', { name: 'Send message', exact: true }).click()
    await expect(page.getByLabel('Conversation')).toContainText('Scripted test response')
    await expect(page.getByLabel('Conversation').locator('li[data-role=assistant]').last()).toHaveAttribute('data-status', 'done')
    await expect(page).toHaveURL(new RegExp(`palette=${palette}.*chat=`))
    const saved = page.url()
    await page.getByRole('button', { name: 'Stored prediction', exact: true }).first().click()
    await expect(dialog).toContainText('Stored evidence')
    await expect(dialog).toContainText('Prediction:')
    expect(await dialog.evaluate(el => getComputedStyle(el).getPropertyValue('--primary').trim())).toBe(color.primary)
    await contrast(page); await noOverflow(page)
    await page.screenshot({ path: `test-results/palette/${palette}-${info.project.name}-source.png` })
    await page.keyboard.press('Escape')
    await contrast(page)
    await page.screenshot({ path: `test-results/palette/${palette}-${info.project.name}-conversation.png` })
    const sidebar = page.getByRole('button', { name: 'Open navigation', exact: true })
    async function openSidebar() { if (await sidebar.isVisible()) await sidebar.click() }
    await openSidebar()
    const nav = page.getByRole('navigation', { name: 'Workspace', exact: true }).filter({ visible: true })
    if (color.sidebar) expect(await nav.evaluate(el => getComputedStyle(el).getPropertyValue('--preview-sidebar').trim())).toBe(color.sidebar)
    await nav.getByRole('button', { name: 'New chat', exact: true }).click()
    await expect(page).toHaveURL(new RegExp(`palette=${palette}$`))
    await openSidebar()
    await nav.getByRole('button', { name: new RegExp(`^Palette ${palette} comparison preview`) }).click()
    await expect(page).toHaveURL(saved)
    await page.reload(); await expect(page.getByLabel('Conversation')).toContainText(`Palette ${palette} comparison preview`)
    await expect(page.locator('[data-workspace-palette]')).toHaveAttribute('data-workspace-palette', palette)
    // Stop is still a real server action; preserve a draft and the palette URL.
    await composer.fill('Describe the attached saved records')
    await page.getByRole('button', { name: 'Send message', exact: true }).click()
    await page.getByRole('button', { name: 'Stop response', exact: true }).click()
    await expect(page.getByLabel('Conversation').locator('li[data-role=assistant]').last()).toHaveAttribute('data-status', /stopped|done/)
    await expect(page).toHaveURL(new RegExp(`palette=${palette}.*chat=`))
    await openSidebar()
    await nav.getByRole('button', { name: `Chat actions: Palette ${palette} comparison preview` }).click()
    const menu = page.getByRole('menu')
    expect(await menu.evaluate(el => getComputedStyle(el).getPropertyValue('--primary').trim())).toBe(color.primary)
    await contrast(page)
    await page.screenshot({ path: `test-results/palette/${palette}-${info.project.name}-menu.png` })
    // Exercise a request error without deleting or altering any existing user chat.
    await page.route('**/conversations/*', async route => route.request().method() === 'DELETE' ? route.fulfill({ status: 503, json: { error: 'preview_failure_check' } }) : route.continue())
    await menu.getByRole('menuitem', { name: 'Delete', exact: true }).click()
    const alert = page.getByRole('alert').filter({ hasText: 'Could not delete chat' }).filter({ visible: true })
    await expect(alert.first()).toBeVisible()
    if (palette !== 'current') await expect(alert.first()).toHaveCSS('color', 'rgb(161, 46, 50)')
    await page.unroute('**/conversations/*')
    await nav.getByRole('button', { name: `Chat actions: Palette ${palette} comparison preview` }).click()
    await page.getByRole('menuitem', { name: 'Delete', exact: true }).click()
    await expect(page).toHaveURL(new RegExp(`palette=${palette}$`))
    await noOverflow(page)
    expect(errors).toEqual([])
  })
}
