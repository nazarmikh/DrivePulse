import { test as base, expect, type Page } from '@playwright/test'
import { spawn, execFileSync, type ChildProcess } from 'node:child_process'
import fs from 'node:fs'
import path from 'node:path'
import { createServer } from 'node:net'
import AxeBuilder from '@axe-core/playwright'

const apiPort = Number(process.env.DRIVEPULSE_HTTP_TEST_API_PORT || 8188)
const root = path.resolve('../backend/scripts')
if (!process.env.DRIVEPULSE_TEST_DATABASE_URL) throw new Error('Set DRIVEPULSE_TEST_DATABASE_URL to disposable PostgreSQL; see docs/frontend-chat-integration.md')
const python = process.env.DRIVEPULSE_HTTP_TEST_PYTHON || 'python'
const test = base.extend<{ scenario: string; smallContext: boolean; backend: void }>({
  scenario: ['normal', { option: true }], smallContext: [false, { option: true }],
  backend: [async ({ scenario, smallContext }, use) => {
    await new Promise<void>((resolve, reject) => { const probe = createServer(); probe.once('error', reject); probe.listen(apiPort, '127.0.0.1', () => probe.close(error => error ? reject(error) : resolve())) })
    fs.mkdirSync(path.resolve('test-results'), { recursive: true })
    const output = fs.openSync(path.resolve('test-results/http-server.log'), 'a')
    const child: ChildProcess = spawn(python, [path.join(root, 'scripted_browser_server.py'), scenario, ...(smallContext ? ['small'] : [])], { stdio: ['ignore', output, output], windowsHide: true })
    try {
      await expect.poll(async () => { try { return (await fetch(`http://127.0.0.1:${apiPort}/configuration`)).status } catch { return 0 } }, { timeout: 90000 }).toBe(200)
      await use()
    } finally { if (child.exitCode === null && child.signalCode === null) { if (process.platform === 'win32') execFileSync('taskkill', ['/PID', String(child.pid), '/T', '/F'], { stdio: 'ignore' }); else child.kill() }; fs.closeSync(output) }
  }, { auto: true, timeout: 120000 }],
})
const api = `http://127.0.0.1:${apiPort}`
async function question(page: Page, text: string) { const before = await page.locator('li[data-role=assistant]').count(); await page.getByRole('textbox', { name: 'Ask a general question or about selected drives' }).fill(text); await page.getByRole('button', { name: 'Send message', exact: true }).click(); await expect(page.locator('li[data-role=assistant]')).toHaveCount(before + 1) }
async function finished(page: Page) { await expect(page.getByLabel('Conversation').locator('li[data-role=assistant]').last()).toHaveAttribute('data-status', 'done', { timeout: 30000 }); await expect(page.getByRole('button', { name: 'Stop response', exact: true })).toHaveCount(0); await expect(page.getByLabel('Conversation')).toContainText('Scripted test response') }
async function stored(page: Page) { const id = new URL(page.url()).searchParams.get('chat'); return (await page.request.get(`${api}/conversations/${id}`)).json() }

test('real catalog, bounded selection, multi-drive context, sources, history and deletion', async ({ page }) => {
  await page.goto('/workspace'); await expect(page.getByRole('checkbox')).toHaveCount(3)
  await expect(page.getByText(process.env.DRIVEPULSE_HTTP_TEST_MODE === 'anthropic' ? /Live Anthropic provider/ : /Local scripted provider/)).toBeVisible()
  await page.getByRole('button', { name: 'Choose drives', exact: true }).click()
  const dialog = page.getByRole('dialog'); await expect(dialog.getByRole('checkbox')).toHaveCount(20)
  for (let i=0;i<10;i++) await dialog.getByRole('checkbox').nth(i).check()
  await expect(dialog.getByRole('checkbox').nth(10)).toBeDisabled()
  for (let i=2;i<10;i++) await dialog.getByRole('checkbox').nth(i).uncheck()
  await dialog.getByRole('button', { name: 'Load more drives' }).click(); await expect(dialog.getByRole('checkbox')).toHaveCount(40)
  await expect(page.getByLabel('Conversation')).toHaveCount(0)
  await dialog.getByRole('button', { name: 'Done', exact: true }).click()
  await question(page, 'Compare the attached predictions'); await finished(page)
  const chat=await stored(page); expect(chat.messages).toHaveLength(1); expect(chat.messages[0].context).toHaveLength(2)
  expect(chat.messages[0].attempts[0].sources).toHaveLength(2)
  await page.getByLabel('Conversation').getByRole('button', { name: /^Prediction · / }).first().click()
  await expect(page.getByRole('dialog')).toContainText(chat.messages[0].context[0].prediction_id)
  await expect(page.getByRole('dialog')).toContainText(chat.messages[0].context[0].snapshot_id)
  await page.keyboard.press('Escape')
  await page.getByRole('group', { name: 'Selected drives' }).getByRole('button').first().click()
  await question(page, 'Now explain the remaining selected drive'); await finished(page)
  const after=await stored(page); expect(after.messages[0].context).toEqual(chat.messages[0].context); expect(after.messages[1].context).toHaveLength(1)
  const url=page.url(); await page.reload(); await expect(page.getByLabel('Conversation')).toContainText('Compare the attached predictions')
  await expect(page.getByRole('group', { name: 'Selected drives' }).getByRole('button')).toHaveCount(1)
  await page.getByRole('button', { name: 'New chat', exact: true }).click(); await expect(page.getByRole('heading', { name: 'What would you like to investigate?' })).toBeVisible()
  await page.getByRole('button', { name: /^Compare the attached predictions/ }).click(); await expect(page).toHaveURL(url)
  await page.getByRole('button', { name: `Chat actions: ${chat.title}` }).click(); await page.getByRole('menuitem', { name: 'Delete', exact: true }).click(); await expect(page.getByLabel('Conversation')).toHaveCount(0)
  expect((await page.request.get(`${api}/conversations/${chat.id}`)).status()).toBe(404)
})

test('general question needs no selection; saved metadata is filtered without generation', async ({ page }) => {
  await page.goto('/workspace'); await expect(page.getByRole('checkbox')).toHaveCount(3)
  await expect(page.getByText(process.env.DRIVEPULSE_HTTP_TEST_MODE === 'anthropic' ? /Live Anthropic provider/ : /Local scripted provider/)).toBeVisible()
  await page.getByRole('button', { name: 'Choose drives', exact: true }).click()
  await page.getByLabel('Saved flag', { exact: true }).selectOption('false')
  await expect(page.getByRole('dialog').getByRole('checkbox')).toHaveCount(20)
  await expect(page.getByRole('dialog').locator('fieldset').getByText('Not model-flagged', { exact: true })).toHaveCount(20)
  await page.getByRole('button', { name: 'Done', exact: true }).click()
  await question(page, 'What is this local demo?'); await finished(page)
  const chat=await stored(page); expect(chat.messages[0].context).toEqual([]); expect(chat.messages[0].attempts[0].sources).toEqual([])
  if (process.env.DRIVEPULSE_HTTP_TEST_MODE !== 'anthropic') expect(chat.messages[0].attempts[0].usage.output_tokens).toBeNull()
})

test.describe('slow scripted generation', () => {
  test.use({ scenario: 'slow' })
  test('stream reload and network reconnect do not duplicate; Stop preserves draft and partial output', async ({ page, context }) => {
    await page.goto('/workspace'); await expect(page.getByRole('checkbox')).toHaveCount(3)
    await question(page, 'Slow response please')
    await expect(page.getByLabel('Conversation')).toContainText('Scripted test response')
    await expect(page.getByRole('button', { name: 'Stop response' })).toBeVisible()
    await page.reload(); await expect(page.getByRole('button', { name: 'Stop response' })).toBeVisible()
    await context.setOffline(true); await page.waitForTimeout(450); await context.setOffline(false)
    await page.getByRole('textbox').fill('Keep this unsent draft')
    await expect(page.getByRole('button', { name: 'Stop response' })).toBeEnabled(); await page.getByRole('textbox').press('Enter')
    await page.getByRole('button', { name: 'Stop response' }).click()
    await expect(page.getByLabel('Conversation')).toContainText('Response stopped')
    await expect(page.getByRole('textbox')).toHaveValue('Keep this unsent draft')
    const chat=await stored(page); expect(chat.messages).toHaveLength(1); expect(chat.messages[0].attempts).toHaveLength(1)
    const answer=chat.messages[0].attempts[0].text; expect(answer.match(/Scripted test response/g)).toHaveLength(1)
    await expect(page.getByLabel('Conversation')).toContainText(answer)
  })
  test('switching chats detaches stream and generation completes', async ({ page }) => {
    await page.goto('/workspace'); await expect(page.getByRole('checkbox')).toHaveCount(3)
    await question(page, 'Continue while away'); await expect(page.getByRole('button', { name: 'Stop response' })).toBeVisible()
    const chat=await stored(page)
    await page.getByRole('button', { name: 'New chat', exact: true }).click()
    await page.getByRole('textbox').fill('A separate draft')
    await expect.poll(async () => (await (await page.request.get(`${api}/conversations/${chat.id}`)).json()).messages[0].attempts[0].status, { timeout: 15000 }).toBe('completed')
    await page.getByRole('button', { name: /^Continue while away/ }).click(); await finished(page)
    expect((await stored(page)).messages[0].attempts).toHaveLength(1)
  })
})

test.describe('configured failure', () => {
  test.use({ scenario: 'fail-once' })
  test('explicit retry uses the same question and attempt lineage', async ({ page }) => {
    await page.goto('/workspace'); await expect(page.getByRole('checkbox')).toHaveCount(3)
    await question(page, 'Test explicit retry'); await expect(page.getByLabel('Conversation')).toContainText('Response failed')
    await page.getByRole('button', { name: 'Retry response' }).click(); await expect(page.getByLabel('Conversation')).toContainText('Attempt 2'); await finished(page)
    const chat=await stored(page); expect(chat.messages).toHaveLength(1); expect(chat.messages[0].attempts).toHaveLength(2)
    expect(chat.messages[0].attempts[1].parent_id).toBe(chat.messages[0].attempts[0].id)
  })
})
test.describe('configured incomplete', () => {
  test.use({ scenario: 'incomplete' })
  test('incomplete answers are labeled', async ({ page }) => {
    await page.goto('/workspace'); await expect(page.getByRole('checkbox')).toHaveCount(3)
    await question(page, 'Test incomplete output'); await expect(page.getByLabel('Conversation')).toContainText('Response incomplete')
    expect((await stored(page)).messages[0].attempts[0].status).toBe('incomplete')
  })
})
test.describe('context limit', () => {
  test.use({ smallContext: true })
  test('oversized follow-up preserves saved history and unsent question', async ({ page }) => {
    await page.goto('/workspace'); await expect(page.getByRole('checkbox')).toHaveCount(3)
    await question(page, 'Short first question'); await finished(page)
    const before=await stored(page)
    await page.getByRole('textbox').fill('x'.repeat(8192)); await page.getByRole('button', { name: 'Send message' }).click(); await expect(page.getByRole('main').getByRole('alert')).toContainText('context limits')
    expect((await stored(page)).messages).toEqual(before.messages); await expect(page.getByRole('textbox')).toHaveValue('x'.repeat(8192))
  })
})
test('mobile picker and composer remain keyboard accessible without overflow', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 }); await page.goto('/workspace'); await expect(page.getByRole('checkbox')).toHaveCount(3)
  const choose=page.getByRole('button', { name: 'Choose drives', exact: true }); await choose.focus(); await page.keyboard.press('Enter')
  const check=page.getByRole('dialog').getByRole('checkbox').first(); await check.focus(); await page.keyboard.press('Space'); await expect(check).toBeChecked()
  await page.keyboard.press('Escape'); await expect(choose).toBeFocused()
  const composer=page.getByRole('textbox'); await composer.fill('Keyboard question'); await composer.press('Enter'); await finished(page)
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy()
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([])
  await page.screenshot({ path: 'test-results/http/mobile-chat.png', fullPage: true })
})

test('uncertain submission response reuses request identity without duplicate generation', async ({ page }) => {
  await page.goto('/workspace'); await expect(page.getByRole('checkbox')).toHaveCount(3)
  let delivered = false, rejectRead = true
  const keys: string[] = []
  await page.route('**/conversations/*/messages', async route => {
    keys.push(route.request().postDataJSON().request_id)
    if (!delivered) { await route.fetch(); delivered = true; await route.abort('failed') }
    else await route.continue()
  })
  await page.route('**/conversations/*', async route => {
    if (delivered && rejectRead && route.request().method() === 'GET') { rejectRead = false; await route.abort('failed') }
    else await route.continue()
  })
  await page.getByRole('textbox').fill('Keep exactly one submitted question')
  await page.getByRole('button', { name: 'Send message' }).click()
  await expect(page.getByRole('main').getByRole('alert')).toBeVisible()
  await expect(page.getByRole('textbox')).toHaveValue('Keep exactly one submitted question')
  await page.getByRole('button', { name: 'Send message' }).click()
  await expect(page.locator('li[data-role=assistant]')).toHaveCount(1); await finished(page)
  expect(keys).toHaveLength(2); expect(keys[1]).toBe(keys[0])
  const chat=await stored(page); expect(chat.messages).toHaveLength(1); expect(chat.messages[0].attempts).toHaveLength(1)
})

test('automatic search debounces edits, cancels stale requests and retains criteria and selection', async ({ page }) => {
  const requests: URL[]=[]
  page.on('request', request => { if(request.url().includes('/drives?')) requests.push(new URL(request.url())) })
  await page.goto('/workspace'); await expect(page.getByRole('checkbox')).toHaveCount(3)
  await expect.poll(() => requests.length).toBe(2) // One picker page and independent flagged cards.
  await page.getByRole('checkbox').first().check()
  const selectedName=await page.getByRole('group', { name: 'Selected drives' }).innerText()
  await page.getByRole('button', { name: 'Choose drives', exact: true }).click()
  const dialog=page.getByRole('dialog'), field=dialog.locator('fieldset'), filter=page.getByLabel('Saved flag', { exact: true }), input=page.getByLabel('Serial or model')
  await expect(dialog.getByRole('button', { name:'Search drives' })).toHaveCount(0)
  expect(requests).toHaveLength(2) // Opening the picker and selecting did not fetch again.
  await input.fill('TO'); await input.fill('TOSH'); await input.fill('TOSHIBA'); await input.press('Enter')
  await page.waitForTimeout(120); expect(requests).toHaveLength(2)
  await expect.poll(() => requests.length).toBe(3)
  await expect(field.getByRole('checkbox')).toHaveCount(20)
  expect(requests.at(-1)?.searchParams.get('q')).toBe('TOSHIBA')
  await input.press('Enter'); await page.waitForTimeout(400)
  expect(requests).toHaveLength(3); await expect(dialog).toBeVisible()
  await expect(page.getByLabel('Conversation')).toHaveCount(0)
  await dialog.getByRole('button', { name:'Load more drives' }).click()
  await expect(field.getByRole('checkbox')).toHaveCount(40)
  expect(requests.at(-1)?.searchParams.get('q')).toBe('TOSHIBA'); expect(requests.at(-1)?.searchParams.has('cursor')).toBe(true)
  // Filter changes consume the latest typed text immediately and cancel its timer.
  await input.fill('MG07'); const before=requests.length
  await filter.selectOption('false')
  await expect.poll(() => requests.length).toBe(before+1)
  await expect(field.getByRole('checkbox')).not.toHaveCount(0)
  const latest=requests.at(-1)!
  expect(latest.searchParams.get('q')).toBe('MG07'); expect(latest.searchParams.get('flagged')).toBe('false'); expect(latest.searchParams.has('cursor')).toBe(false)
  await page.waitForTimeout(400); expect(requests).toHaveLength(before+1)
  // Clearing and deleting both search automatically, preserving the filter.
  await input.fill(''); await expect(field.getByRole('checkbox')).toHaveCount(20)
  expect(requests.at(-1)?.searchParams.get('q')).toBe(''); expect(requests.at(-1)?.searchParams.get('flagged')).toBe('false')
  await input.fill('no-such-drive'); await expect(dialog.getByText('No matching drives.')).toBeVisible()
  await input.press('ControlOrMeta+A'); await input.press('Backspace'); await expect(field.getByRole('checkbox')).toHaveCount(20)
  // Hold an older response while a newer request succeeds; late responses cannot replace it.
  let release!:()=>void, delayed=false, delivered=false
  const gate=new Promise<void>(resolve=>{release=resolve})
  await page.route('**/drives?**', async route => {
    if(new URL(route.request().url()).searchParams.get('flagged')==='true' && !delayed) {
      const response=await route.fetch(); delayed=true; await gate
      try { await route.fulfill({response}) } catch { /* Aborted obsolete requests need no response. */ }
      delivered=true
    } else await route.continue()
  })
  await filter.selectOption('true'); await expect.poll(()=>delayed).toBe(true)
  await filter.selectOption('false'); await expect(field.getByText('Not model-flagged',{exact:true})).toHaveCount(20)
  release(); await expect.poll(()=>delivered).toBe(true)
  await expect(field.getByText('Not model-flagged',{exact:true})).toHaveCount(20)
  await expect(page.getByRole('group',{name:'Selected drives',includeHidden:true})).toContainText(selectedName)
  await page.route('**/drives?**', route=>route.abort('failed'))
  await input.fill('MG08'); await expect(dialog.getByRole('alert')).toContainText('Could not load drives')
  await page.unroute('**/drives?**'); await input.fill(''); await expect(field.getByRole('checkbox')).toHaveCount(20)
  await dialog.getByRole('button',{name:'Done',exact:true}).click()
  await expect(page.locator('main fieldset').getByText('Model-flagged',{exact:true})).toHaveCount(3)
  expect((await (await page.request.get(`${api}/conversations`)).json())).toHaveLength(0)
})

test('picker controls stay aligned across populated, loading, empty and cleared states', async ({ page }) => {
  await page.goto('/workspace'); await expect(page.getByRole('checkbox')).toHaveCount(3)
  for (const width of [1280, 360]) {
    await page.setViewportSize({width,height:900})
    await page.getByRole('button',{name:'Choose drives',exact:true}).click()
    const dialog=page.getByRole('dialog'), input=page.getByLabel('Serial or model'), filter=page.getByLabel('Saved flag',{exact:true})
    await expect(dialog.getByRole('checkbox')).toHaveCount(20)
    // Measure after the existing opening transition, not while the panel is sliding in.
    await dialog.evaluate(async el=>{await Promise.all(el.getAnimations().map(animation=>animation.finished))})
    const boxes=async()=>Promise.all([input.boundingBox(),filter.boundingBox(),input.locator('..').boundingBox(),filter.locator('..').boundingBox()])
    const initial=await boxes()
    expect(initial[0]!.height).toBe(initial[1]!.height)
    if(width>640) {
      expect(initial[0]!.y).toBe(initial[1]!.y); expect(initial[2]!.y).toBe(initial[3]!.y)
      expect(initial[0]!.x+initial[0]!.width).toBeLessThan(initial[1]!.x)
    } else expect(initial[0]!.y+initial[0]!.height).toBeLessThan(initial[1]!.y)
    let release!:()=>void, pending=false
    const gate=new Promise<void>(resolve=>{release=resolve})
    await page.route('**/drives?**',async route=>{
      if(new URL(route.request().url()).searchParams.get('q')==='no-such-drive') {
        const response=await route.fetch(); pending=true; await gate; await route.fulfill({response})
      } else await route.continue()
    })
    try {
      await input.fill('no-such-drive'); await expect.poll(()=>pending).toBe(true)
      await expect(dialog.getByRole('status')).toBeVisible()
      expect(await boxes()).toEqual(initial)
      release(); await expect(dialog.getByText('No matching drives.')).toBeVisible()
      expect(await boxes()).toEqual(initial)
      await input.fill(''); await expect(dialog.getByRole('checkbox')).toHaveCount(20)
      expect(await boxes()).toEqual(initial)
      expect(await dialog.evaluate(el=>el.scrollWidth<=el.clientWidth)).toBe(true)
      expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true)
    } finally {release(); await page.unrouteAll({behavior:'wait'})}
    await dialog.getByRole('button',{name:'Done',exact:true}).click()
  }
})

test('workspace feedback has visible focus, stable geometry and reduced motion on mobile', async ({ page, browser }) => {
  await page.goto('/workspace'); const choose=page.getByRole('button',{name:'Choose drives',exact:true})
  await expect(choose).toBeEnabled(); await choose.focus()
  expect(await choose.evaluate(el=>getComputedStyle(el).outlineStyle)).toBe('solid')
  expect(await choose.evaluate(el=>getComputedStyle(el).transitionDuration)).toBe('0.15s')
  const rect=await choose.boundingBox(), border=await choose.evaluate(el=>getComputedStyle(el).borderColor)
  await choose.hover(); await expect.poll(()=>choose.evaluate(el=>getComputedStyle(el).borderColor)).not.toBe(border)
  await page.mouse.down()
  expect(await choose.boundingBox()).toEqual(rect)
  await expect.poll(()=>choose.evaluate(el=>getComputedStyle(el).boxShadow)).not.toBe('none')
  await page.mouse.up(); await expect(page.getByRole('dialog')).toBeVisible()
  await page.getByRole('button',{name:'Done',exact:true}).click(); await expect(choose).toBeFocused()
  await page.emulateMedia({reducedMotion:'reduce'})
  expect(await choose.evaluate(el=>getComputedStyle(el).transitionDuration)).toBe('0s')
  const touch=await browser.newContext({viewport:{width:360,height:800},isMobile:true,hasTouch:true,reducedMotion:'reduce'})
  try {
    const mobile=await touch.newPage(); await mobile.goto(page.url())
    const mobileChoose=mobile.getByRole('button',{name:'Choose drives',exact:true})
    await expect(mobileChoose).toBeEnabled(); await mobileChoose.tap()
    await mobile.getByLabel('Serial or model').fill('MG07'); await expect(mobile.getByRole('dialog').getByRole('checkbox')).not.toHaveCount(0)
    expect(await mobile.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true)
    await mobile.getByRole('button',{name:'Done',exact:true}).tap(); await expect(mobileChoose).toBeFocused()
  } finally { await touch.close() }
})

test('sidebar menu deletes inactive and active chats with keyboard on mobile; failures preserve state', async ({ page }) => {
  await page.goto('/workspace'); await expect(page.getByRole('checkbox')).toHaveCount(3)
  await question(page,'First saved chat'); await finished(page); const first=await stored(page)
  await page.getByRole('button', { name: 'New chat', exact: true }).click()
  await question(page,'Second active chat'); await finished(page); const second=await stored(page), url=page.url()
  await page.setViewportSize({ width:360,height:800 })
  await page.getByRole('button', { name:'Open navigation' }).click()
  const trigger=page.getByRole('button', { name:'Chat actions: First saved chat' })
  await trigger.focus(); await page.keyboard.press('Enter')
  await expect(page.getByRole('menuitem', { name:'Delete',exact:true })).toBeVisible(); await expect(page).toHaveURL(url)
  await page.route(`**/conversations/${first.id}`, route => route.request().method()==='DELETE' ? route.abort('failed') : route.continue())
  await page.getByRole('menuitem', { name:'Delete',exact:true }).click()
  await expect(page.getByRole('dialog').getByRole('alert')).toContainText('Could not delete chat')
  await expect(trigger).toBeVisible(); await expect(page).toHaveURL(url)
  await page.unroute(`**/conversations/${first.id}`)
  await trigger.click(); await page.getByRole('menuitem', { name:'Delete',exact:true }).click()
  await expect(trigger).toHaveCount(0); await expect(page).toHaveURL(url)
  expect((await page.request.get(`${api}/conversations/${first.id}`)).status()).toBe(404)
  expect((await page.request.get(`${api}/conversations/${second.id}`)).status()).toBe(200)
  const active=page.getByRole('button', { name:'Chat actions: Second active chat' })
  await active.focus(); await page.keyboard.press('Enter'); await page.keyboard.press('ArrowDown'); await page.keyboard.press('Enter')
  await expect(page.getByRole('heading', { name:'What would you like to investigate?' })).toBeVisible()
  expect((await page.request.get(`${api}/conversations/${second.id}`)).status()).toBe(404)
})

test.describe('composer stop action', () => {
  test.use({scenario:'slow'})
  test('Send becomes Stop, Enter cannot resubmit, and Stop preserves the draft', async ({ page }) => {
    await page.goto('/workspace'); await expect(page.getByRole('checkbox')).toHaveCount(3)
    const composer=page.getByRole('textbox'), send=page.getByRole('button', { name:'Send message',exact:true })
    let release!:()=>void, pending=false
    const gate=new Promise<void>(resolve=>{release=resolve})
    await page.route('**/conversations/*/messages',async route=>{pending=true;await gate;await route.continue()})
    await composer.fill('Question to stop'); await send.click(); await expect.poll(()=>pending).toBeTruthy()
    await expect(page.getByRole('button', { name:'Submitting message' })).toBeDisabled()
    await expect(page.getByRole('button', { name:'Stop response' })).toHaveCount(0)
    release(); const stop=page.getByRole('button',{name:'Stop response',exact:true}); await expect(stop).toBeEnabled()
    await composer.fill('Preserved draft'); await composer.press('Shift+Enter'); await composer.press('Enter')
    await expect(composer).toHaveValue('Preserved draft\n')
    await expect(page.locator('li[data-role=user]')).toHaveCount(1)
    await stop.focus(); await page.keyboard.press('Enter')
    await expect(page.getByLabel('Conversation')).toContainText('Response stopped')
    await expect(send).toBeEnabled(); await expect(composer).toHaveValue('Preserved draft\n')
    const chat=await stored(page); expect(chat.messages).toHaveLength(1); expect(chat.messages[0].attempts).toHaveLength(1)
  })
})

test.describe('stop gesture at completion', () => {
  test.use({scenario:'slow'})
  test('releasing Stop after completion never submits the saved draft', async ({page}) => {
    await page.goto('/workspace'); await expect(page.getByRole('checkbox')).toHaveCount(3)
    await question(page,'Allow this answer to complete normally')
    await expect(page.getByLabel('Conversation')).toContainText('Scripted test response')
    await page.getByRole('textbox').fill('Do not accidentally send this')
    const stop=page.getByRole('button',{name:'Stop response',exact:true});await stop.focus()
    await page.keyboard.down('Enter'); await finished(page); await page.keyboard.up('Enter')
    await expect(page.getByRole('button',{name:'Send message',exact:true})).toBeEnabled()
    await expect(page.getByRole('textbox')).toHaveValue('Do not accidentally send this')
    expect((await stored(page)).messages).toHaveLength(1)
  })
})


test('provider mismatch blocks the workspace before submitting a question', async ({ page }) => {
  let submissions = 0
  page.on('request', request => { if (request.method() === 'POST') submissions++ })
  await page.route('**/configuration', route => route.fulfill({ json: {
    provider_mode: process.env.DRIVEPULSE_HTTP_TEST_MODE === 'anthropic' ? 'scripted' : 'anthropic'
  } }))
  await page.goto('/workspace')
  await expect(page.getByRole('main').getByRole('alert')).toContainText('provider differs')
  await expect(page.getByRole('button', { name: 'Choose drives', exact: true })).toBeDisabled()
  await expect(page.getByRole('button', { name: 'Send message', exact: true })).toHaveCount(0)
  expect(submissions).toBe(0)
})


test.describe('stored Markdown answer', () => {
  test.use({ scenario: 'markdown' })
  test('streamed formatting and source inspection survive reload without changing raw saved text or selection', async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 800 })
    await page.goto('/workspace'); await expect(page.getByRole('checkbox')).toHaveCount(3)
    await page.getByRole('checkbox').first().check()
    await question(page, 'Show the Markdown test fixture'); await finished(page)
    await expect(page.getByRole('heading', { name: 'Evidence summary', exact: true })).toBeVisible()
    await expect(page.getByRole('table').getByRole('row')).toHaveCount(3)
    await expect(page.getByRole('group', { name: 'Selected drives' }).getByRole('button')).toHaveCount(1)
    const before=await stored(page)
    expect(before.messages[0].attempts[0].text).toContain('**Conclusion:**')
    expect(before.messages[0].attempts[0].text).not.toContain("Now I'll check")
    expect(before.messages[0].attempts[0].text).toContain('| Evidence | Meaning |')
    await page.reload(); await expect(page.getByRole('table')).toBeVisible()
    const after=await stored(page)
    expect(after.messages[0].attempts[0].text).toBe(before.messages[0].attempts[0].text)
    await page.getByRole('button', { name: /^Prediction · / }).click()
    await expect(page.getByRole('dialog')).toContainText(before.messages[0].context[0].prediction_id)
    await expect(page.getByRole('dialog')).toContainText(before.messages[0].context[0].snapshot_id)
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
  })
})


test('provider copy is consistent in empty, streaming and reopened chats on desktop and mobile', async ({ page }) => {
  const live = process.env.DRIVEPULSE_HTTP_TEST_MODE === 'anthropic'
  await page.goto('/workspace'); await expect(page.getByRole('checkbox')).toHaveCount(3)
  const check = async () => {
    await expect(page.getByTestId('provider-banner')).toContainText(live ? 'Live Anthropic provider' : 'Local scripted provider')
    await expect(page.getByTestId('composer-provider')).toContainText(live ? 'Live AI' : 'no real LLM')
    await expect(page.getByText('Frontend demo · 15 May 2026', { exact: true })).toHaveCount(0)
    // The offline provider deliberately returns scripted text even in the live-labelled
    // transport harness; inspect application notices, not generated/user message text.
    if (live) {
      const notices = await page.locator('[data-testid="provider-banner"], [data-testid="composer-provider"], [data-testid="evidence-notice"]').allTextContents()
      expect(notices.join(' ')).not.toMatch(/no real LLM|scripted HTTP responses/i)
    }
  }
  await check()
  await expect(page.getByTestId('evidence-notice')).toContainText(live ? 'live AI provider' : 'scripted test output')
  await page.getByRole('checkbox').first().check()
  await question(page, 'Offline provider-label contract test'); await check(); await finished(page)
  await page.reload(); await finished(page); await check()
  await page.setViewportSize({ width: 360, height: 800 }); await check()
  await page.getByRole('button', { name: 'Open navigation' }).click()
  const nav = page.getByRole('navigation', { name: 'Workspace', exact: true }).filter({visible:true})
  await expect(nav.getByText('Local demo', {exact:true})).toHaveCount(0)
  await expect(nav.getByRole('link', {name:'Documentation',exact:true})).toBeVisible()
})
