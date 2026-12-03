import { test, expect } from '@playwright/test'

const profile = {
  user_name: 'Demo Trader',
  user_id: 'DEMO01',
  products: ['CNC', 'MIS', 'NRML'],
  exchanges: ['NSE', 'BSE', 'NFO'],
}

const row = {
  rank: 1, ticker: 'INFY', company: 'Infosys Limited', crossover_type: 'Bullish',
  action_label: 'BUY CANDIDATE', crossover_date: '2026-11-30', close: 1500,
  entry_reference: 1500, atr: 20, stop_price: 1470, target_1: 1530, target_2: 1560,
  sma_short: 1490, sma_long: 1485, holding_quantity: 10, average_price: 1400,
  last_price: 1500, portfolio_pnl: 1000, signal_state: 'No recent crossover',
}

const summary = {
  signals_found: 1, matched: 1, constituents: 1, failed: 0, max_stocks: 100,
  short_period: 6, long_period: 30, as_of: '2026-12-02T10:30:00+05:30',
  atr_period: 14, stop_atr_multiple: 1.5, target_r_multiples: [1, 2],
  portfolio: { holding_count: 1, unsupported_exchange_holdings: 0 },
  data_quality: { status: 'complete', latest_available_candle_date: '2026-11-30', requested_through_date: '2026-12-01', symbols_with_history: 1, warnings: [] },
  data_provenance: {},
}

async function mockBackend(page, onMySignalScan) {
  await page.route('http://127.0.0.1:8000/**', async (route) => {
    const request = route.request()
    const url = new URL(request.url())
    if (url.pathname === '/api/auth/status') return route.fulfill({ json: { authenticated: true } })
    if (url.pathname === '/api/profile') return route.fulfill({ json: profile })
    if (url.pathname === '/api/signals/scans' && request.method() === 'POST') return route.fulfill({ json: { job_id: 'ui-test-job' } })
    if (url.pathname === '/api/signals/my-stocks/scans' && request.method() === 'POST') {
      onMySignalScan?.()
      return route.fulfill({ json: { job_id: 'ui-test-job' } })
    }
    if (url.pathname === '/api/signals/scans/ui-test-job') return route.fulfill({ json: { status: 'complete', progress: 100, summary, results: [row], highlights: { bullish: [row], bearish: [] } } })
    if (url.pathname === '/api/auth/session' && request.method() === 'DELETE') return route.fulfill({ status: 204, body: '' })
    return route.fulfill({ status: 404, json: { detail: `Unmocked UI test request: ${url.pathname}` } })
  })
}

async function expectGapBetween(page, upperSelector, lowerSelector, screenName) {
  const upper = await page.locator(upperSelector).boundingBox()
  const lower = await page.locator(lowerSelector).boundingBox()
  expect(upper, `${screenName} upper section is present`).not.toBeNull()
  expect(lower, `${screenName} lower section is present`).not.toBeNull()
  const gap = lower.y - (upper.y + upper.height)
  expect(gap, `${screenName} section gap stays consistent`).toBeGreaterThanOrEqual(16)
  expect(gap, `${screenName} section gap stays consistent`).toBeLessThanOrEqual(32)
}

async function expectScannerControlSpacing(page, screenName) {
  const fields = await page.locator('.number-wrap').evaluateAll((elements) => elements.filter((element) => element.getClientRects().length).map((element) => {
    const input = element.querySelector('input')
    const unit = element.querySelector('small')
    const inputStyle = getComputedStyle(input)
    const wrapperStyle = getComputedStyle(element)
    return { paddingRight: parseFloat(inputStyle.paddingRight), gap: parseFloat(wrapperStyle.gap), inputRight: input.getBoundingClientRect().right, unitLeft: unit.getBoundingClientRect().left }
  }))
  for (const field of fields) {
    expect(field.paddingRight, `${screenName} reserves room for number steppers`).toBeGreaterThanOrEqual(18)
    expect(field.gap, `${screenName} keeps units clear of the input`).toBeGreaterThanOrEqual(6)
    expect(field.unitLeft - field.inputRight, `${screenName} keeps a visible unit gap`).toBeGreaterThanOrEqual(6)
  }
  const button = await page.locator('.generate-button:visible').evaluate((element) => {
    const textNode = [...element.childNodes].find((node) => node.nodeType === Node.TEXT_NODE && node.textContent.trim())
    const range = document.createRange()
    range.selectNodeContents(textNode)
    const label = range.getBoundingClientRect()
    const bounds = element.getBoundingClientRect()
    return Math.abs((label.left + label.right) / 2 - (bounds.left + bounds.right) / 2)
  })
  expect(button, `${screenName} scanner button text is centered`).toBeLessThanOrEqual(8)
}

async function expectLayoutFits(page, screenName) {
  const sizes = await page.evaluate(() => ({
    viewport: document.documentElement.clientWidth,
    document: document.documentElement.scrollWidth,
    body: document.body.scrollWidth,
  }))
  expect(sizes.document, `${screenName} has horizontal document overflow`).toBeLessThanOrEqual(sizes.viewport)
  expect(sizes.body, `${screenName} has horizontal body overflow`).toBeLessThanOrEqual(sizes.viewport)

  const surfaces = page.locator('.login-card, .welcome-panel, .profile-card, .scanner-controls, .signal-guide, .signals-empty, .signals-table-wrap')
  for (const surface of await surfaces.all()) {
    if (!(await surface.isVisible())) continue
    const box = await surface.boundingBox()
    expect(box, `${screenName} surface has a rendered box`).not.toBeNull()
    expect(box.x, `${screenName} surface starts inside the viewport`).toBeGreaterThanOrEqual(0)
    expect(box.x + box.width, `${screenName} surface ends inside the viewport`).toBeLessThanOrEqual(sizes.viewport + 1)
  }
}

for (const viewport of [{ name: 'desktop', width: 1440, height: 1000 }, { name: 'phone', width: 390, height: 844 }]) {
  test.describe(`${viewport.name} layout`, () => {
    test.use({ viewport: { width: viewport.width, height: viewport.height } })

    test('login screen spacing fits the viewport', async ({ page }) => {
      await page.route('http://127.0.0.1:8000/api/auth/status', (route) => route.fulfill({ json: { authenticated: false } }))
      await page.route('http://127.0.0.1:8000/api/providers/active', (route) => route.fulfill({ json: { id: 'zerodha', name: 'Zerodha Kite Connect', authorization_code_label: 'Request token' } }))
      await page.goto('/')
      await expect(page.getByRole('heading', { name: /welcome back/i })).toBeVisible()
      const card = await page.locator('.login-card').evaluate((element) => { const style = getComputedStyle(element); return { left: parseFloat(style.paddingLeft), right: parseFloat(style.paddingRight) } })
      expect(card.left, 'login card has a readable inner gutter').toBeGreaterThanOrEqual(18)
      expect(card.right, 'login card has a readable inner gutter').toBeGreaterThanOrEqual(18)
      await expectLayoutFits(page, 'login')
    })

    test('login form follows the backend-selected provider without a UI selector', async ({ page }) => {
      let submittedLogin = null
      await page.route('http://127.0.0.1:8000/api/auth/status', (route) => route.fulfill({ json: { authenticated: false } }))
      await page.route('http://127.0.0.1:8000/api/providers/active', (route) => route.fulfill({ json: { id: 'upstox', name: 'Upstox', authorization_code_label: 'Authorization code' } }))
      await page.route('http://127.0.0.1:8000/api/auth/login', async (route) => {
        submittedLogin = route.request().postDataJSON()
        await route.fulfill({ json: { authenticated: true } })
      })
      await page.route('http://127.0.0.1:8000/api/profile', (route) => route.fulfill({ json: profile }))
      await page.goto('/')
      await expect(page.getByText('Upstox app details')).toBeVisible()
      await expect(page.getByLabel('Authorization code')).toBeVisible()
      await expect(page.getByRole('button', { name: /open upstox login/i })).toBeVisible()
      await expect(page.getByRole('combobox')).toHaveCount(0)
      await page.getByLabel('API key').fill('upstox-client-id')
      await page.getByLabel('API secret').fill('upstox-client-secret')
      await page.getByLabel('Authorization code').fill('one-time-code')
      await page.getByRole('button', { name: /connect to upstox/i }).click()
      await expect(page.getByRole('tab', { name: 'Overview' })).toBeVisible()
      expect(submittedLogin).toEqual({ credentials: { api_key: 'upstox-client-id', api_secret: 'upstox-client-secret', request_token: 'one-time-code' } })
    })


    test('theme selection changes appearance and persists after reload', async ({ page }) => {
      await mockBackend(page)
      await page.goto('/')
      const selector = page.getByRole('combobox', { name: 'Color theme' })
      const themeBackgrounds = new Set()
      for (const theme of ['light', 'colorful', 'dark']) {
        await selector.selectOption(theme)
        await expect(page.locator('.dashboard-shell')).toHaveAttribute('data-theme', theme)
        const background = await page.locator('.dashboard-shell').evaluate((element) => getComputedStyle(element).getPropertyValue('--bg').trim())
        themeBackgrounds.add(background)
        await expectLayoutFits(page, `${theme} theme`)
        if (theme !== 'dark') {
          for (const tab of ['User', 'Signals', 'My Signal']) {
            await page.getByRole('tab', { name: tab }).click()
            if (tab === 'User') await expect(page.getByRole('heading', { name: 'Your profile' })).toBeVisible()
            if (tab === 'Signals') {
              await expect(page.getByRole('heading', { name: 'Signals', exact: true })).toBeVisible()
              await page.getByRole('button', { name: /generate signals/i }).click()
              await expect(page.getByRole('row').filter({ hasText: 'INFY' })).toBeVisible()
            }
            if (tab === 'My Signal') {
              await page.getByRole('button', { name: /refresh/i }).click()
              await expect(page.getByRole('row').filter({ hasText: 'INFY' })).toBeVisible()
            }
            await expectLayoutFits(page, `${theme} ${tab}`)
          }
          await page.getByRole('tab', { name: 'Overview' }).click()
        }
      }
      expect(themeBackgrounds.size, 'each theme uses a distinct page background').toBe(3)
      await selector.selectOption('colorful')
      await page.reload()
      await expect(page.getByRole('combobox', { name: 'Color theme' })).toHaveValue('colorful')
      await expect(page.locator('.dashboard-shell')).toHaveAttribute('data-theme', 'colorful')
      await expectLayoutFits(page, 'saved colorful theme')
    })

    test('overview, profile, Signals, and My Signal remain within the viewport', async ({ page }) => {
      await mockBackend(page)
      await page.goto('/')
      await expect(page.getByRole('heading', { name: /good to see you, demo/i })).toBeVisible()
      await expectGapBetween(page, '.welcome-panel', '.overview-grid', 'overview')
      await expectLayoutFits(page, 'overview')

      await page.getByRole('tab', { name: 'User' }).click()
      await expect(page.getByRole('heading', { name: 'Your profile' })).toBeVisible()
      await expectGapBetween(page, '.user-view .section-heading', '.profile-card', 'profile')
      await expectLayoutFits(page, 'profile')

      await page.getByRole('tab', { name: 'Signals' }).click()
      await expect(page.getByRole('heading', { name: 'Signals', exact: true })).toBeVisible()
      await expectScannerControlSpacing(page, 'Signals')
      await expectGapBetween(page, '.signals-heading', '.scanner-controls', 'Signals')
      await page.getByRole('button', { name: /generate signals/i }).click()
      await expect(page.getByRole('heading', { name: 'Signal candidates and reference levels' })).toBeVisible()
      await expect(page.getByRole('row').filter({ hasText: 'INFY' })).toBeVisible()
      await expectLayoutFits(page, 'Signals')

      await page.getByRole('tab', { name: 'My Signal' }).click()
      await expect(page.getByRole('heading', { name: 'Your holdings and signals' })).toBeVisible()
      await expectScannerControlSpacing(page, 'My Signal')
      await page.getByRole('button', { name: /refresh/i }).click()
      await expect(page.getByRole('row').filter({ hasText: 'INFY' })).toBeVisible()
      await expectGapBetween(page, '.my-signal-view .signals-heading', '.portfolio-guide', 'My Signal guide')
      await expectGapBetween(page, '.portfolio-guide', '.my-signal-view .scanner-controls', 'My Signal settings')
      await expectLayoutFits(page, 'My Signal')
    })

    test('My Signal restores its last scan and waits for Refresh before calling the API', async ({ page }) => {
      let scanRequests = 0
      await mockBackend(page, () => { scanRequests += 1 })
      await page.goto('/')
      const autoScanRequest = page.waitForRequest(
        (request) => request.url().includes('/api/signals/my-stocks/scans') && request.method() === 'POST',
        { timeout: 750 },
      ).then(() => true).catch(() => false)
      await page.getByRole('tab', { name: 'My Signal' }).click()
      expect(await autoScanRequest, 'opening My Signal does not start a scan').toBe(false)
      expect(scanRequests).toBe(0)
      await expect(page.getByText('Select Refresh to load your current broker holdings and signals.')).toBeVisible()

      await page.getByRole('button', { name: /refresh/i }).click()
      await expect(page.getByRole('row').filter({ hasText: 'INFY' })).toBeVisible()
      await expect.poll(() => page.evaluate(() => sessionStorage.getItem('kiteconnect.latestMySignalScan.v1'))).not.toBeNull()
      expect(scanRequests).toBe(1)

      await page.getByRole('tab', { name: 'Overview' }).click()
      await page.getByRole('tab', { name: 'My Signal' }).click()
      await expect(page.getByRole('row').filter({ hasText: 'INFY' })).toBeVisible()
      expect(scanRequests).toBe(1)

      await page.reload()
      await page.getByRole('tab', { name: 'My Signal' }).click()
      await expect(page.getByRole('row').filter({ hasText: 'INFY' })).toBeVisible()
      expect(scanRequests).toBe(1)
    })
  })
}
