import { test, expect } from '@playwright/test'
import AxeBuilder from '@axe-core/playwright'

const github = 'https://github.com/nazarmikh/DrivePulse'
test('homepage, docs, evaluation anchor and all local link destinations resolve', async ({ page, request }, info) => {
  const errors: string[]=[]; page.on('pageerror', e=>errors.push(e.message))
  await page.goto('/')
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=document.documentElement.clientWidth)).toBeTruthy()
  await expect(page.getByRole('link',{name:'Sign in',exact:true})).toHaveCount(0)
  await expect(page.getByText('Copy ticket',{exact:true})).toHaveCount(0)
  await expect(page.getByRole('figure', { name: 'Illustrative comparison of selected historical drives' })).toBeVisible()
  await page.getByRole('link',{name:'Explore how it works'}).click()
  await expect(page.locator('#how-it-works')).toBeInViewport()
  await page.getByRole('contentinfo').getByRole('link',{name:'Documentation',exact:true}).evaluate(el=>el.scrollIntoView({behavior:'instant',block:'center'}))
  await page.getByRole('contentinfo').getByRole('link',{name:'Documentation',exact:true}).click()
  await expect(page.getByRole('heading',{name:'Using DrivePulse',exact:true})).toBeVisible()
  await page.getByRole('contentinfo').getByRole('link',{name:'Evaluation',exact:true}).evaluate(el=>el.scrollIntoView({behavior:'instant',block:'center'}))
  await page.getByRole('contentinfo').getByRole('link',{name:'Evaluation',exact:true}).click()
  await expect(page).toHaveURL(/\/docs#evaluation$/)
  await expect(page.getByRole('heading',{name:'What evaluation establishes'})).toBeInViewport()
  await expect(page.locator('#evaluation')).toContainText('universal answer correctness')
  await expect(page.locator('#evaluation')).toContainText('do not measure real-LLM answer quality')
  const local=new Set<string>()
  for (const route of ['/', '/docs', '/workspace']) {
    await page.goto(route)
    if(route==='/workspace') await expect(page.getByRole('button',{name:'Choose drives',exact:true})).toBeEnabled()
    const hrefs=await page.locator('a[href]').evaluateAll(links=>links.map(link=>link.getAttribute('href')!))
    for(const href of hrefs) {
      const url=new URL(href,page.url())
      if(url.origin===new URL(page.url()).origin) local.add(url.pathname+url.hash)
      else { expect(url.origin).toBe('https://github.com'); expect(url.pathname.startsWith('/nazarmikh/DrivePulse')).toBeTruthy() }
    }
    await expect(page.getByRole('link',{name:/Sign in|Sign out/})).toHaveCount(0)
    await expect(page.getByText('Alex Tran',{exact:true})).toHaveCount(0)
    await expect(page.getByText('alex.tran@example.com',{exact:true})).toHaveCount(0)
    await expect(page.getByText('Preferences (not in prototype)',{exact:true})).toHaveCount(0)
  }
  for(const destination of local) {
    const [path,fragment]=destination.split('#'), response=await request.get(path)
    expect(response.status(),destination).toBe(200)
    if(fragment) expect(await response.text(),destination).toContain(`id="${decodeURIComponent(fragment)}"`)
  }
  await page.goto('/docs')
  for(const anchor of await page.getByRole('link',{name:'GitHub',exact:true}).all()) await expect(anchor).toHaveAttribute('href',github)
  await expect(page.locator('main')).toContainText('raw log-odds')
  await expect(page.locator('main')).toContainText('15 May 2026')
  await expect(page.locator('main')).toContainText('per-user privacy boundaries')
  expect((await new AxeBuilder({page}).analyze()).violations).toEqual([])
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=document.documentElement.clientWidth)).toBeTruthy()
  await page.screenshot({path:`test-results/navigation-docs-${info.project.name}.png`,fullPage:true})
  expect(errors).toEqual([])
})

test('header and workspace documentation are keyboard accessible on desktop and mobile',async({page},info)=>{
  await page.goto('/')
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=document.documentElement.clientWidth)).toBeTruthy()
  const opener=page.getByRole('button',{name:'Open menu',exact:true,includeHidden:true})
  if(await opener.isVisible()) {
    await opener.focus();await page.keyboard.press('Enter')
    await expect(opener).toHaveAttribute('aria-expanded','true')
    const nav=page.getByRole('navigation',{name:'Mobile',exact:true})
    await expect(nav.getByRole('link',{name:'GitHub',exact:true})).toHaveAttribute('href',github)
    await page.keyboard.press('Escape');await expect(opener).toBeFocused()
    await page.keyboard.press('Enter');await nav.getByRole('link',{name:'Documentation',exact:true}).focus();await page.keyboard.press('Enter')
  } else {
    await page.getByRole('navigation',{name:'Main',exact:true}).getByRole('link',{name:'Documentation',exact:true}).focus();await page.keyboard.press('Enter')
  }
  await expect(page.getByRole('heading',{name:'Using DrivePulse',exact:true})).toBeVisible()
  await page.getByRole('link',{name:'Open workspace',exact:true}).filter({visible:true}).last().focus();await page.keyboard.press('Enter')
  await expect(page.getByRole('button',{name:'Choose drives',exact:true})).toBeEnabled()
  const workspaceMenu=page.getByRole('button',{name:'Open navigation',exact:true})
  if(await workspaceMenu.isVisible()) {await workspaceMenu.focus();await page.keyboard.press('Enter')}
  const workspace=page.getByRole('navigation',{name:'Workspace',exact:true}).filter({visible:true})
  await expect(workspace.getByText('Local demo',{exact:true})).toHaveCount(0)
  await expect(workspace.getByRole('button',{name:/account|preferences|sign out/i})).toHaveCount(0)
  await workspace.getByRole('link',{name:'Documentation',exact:true}).press('Enter')
  await expect(page).toHaveURL(/\/docs$/)
  await expect(page.getByRole('heading',{name:'Using DrivePulse',exact:true})).toBeVisible()
})


test('homepage describes evidence boundaries without operational record claims', async ({ page }, info) => {
  await page.goto('/')
  await expect(page).toHaveTitle(/DrivePulse.*evidence/)
  await expect(page.getByRole('heading', { level: 1 })).toHaveCount(1)
  const main = page.getByRole('main')
  expect(await main.innerText()).not.toMatch(/Seagate|2023|ticket|spare inventory|warranty|0\.82|0\.60|about ten/i)
  await expect(page.getByRole('list', { name: 'Separate evidence sources' }).locator(':scope > li')).toHaveCount(2)
  await expect(page.getByRole('heading', { name: 'Assistant explanation', exact: true })).toBeVisible()
  await expect(main).toContainText('266 curated drives')
  await expect(main).toContainText('16 April–15 May 2026')
  await expect(main).toContainText('not failure probabilities')
  await expect(main).toContainText('Live mode generates answers using a paid AI provider')
  await expect(main).toContainText('A separate keyless mode returns scripted test responses')
  const illustration = page.getByRole('figure', { name: 'Illustrative comparison of selected historical drives' })
  await expect(illustration.getByRole('button')).toHaveCount(0)
  await expect(illustration.getByRole('link')).toHaveCount(0)
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([])
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBeTruthy()
  await page.screenshot({ path: `test-results/homepage-${info.project.name}.png`, fullPage: true })
  await page.goto('/workspace?palette=teal') // Old bookmarks no longer select a theme.
  await expect(page.getByRole('button', { name: 'Choose drives', exact: true })).toBeEnabled()
  await expect(page.locator('[data-workspace-palette]')).toHaveCount(0)
  expect(await page.locator('body').evaluate(el => getComputedStyle(el).getPropertyValue('--primary').trim())).toBe('#565f9c')
})
