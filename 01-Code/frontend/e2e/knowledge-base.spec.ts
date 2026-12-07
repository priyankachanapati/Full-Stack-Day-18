import { expect, test, type APIRequestContext } from '@playwright/test'

// Day 17 Mini-Project 2, end to end with the REAL embedding model (all-MiniLM-L6-v2, local) and a real
// ChromaDB folder of this run: resolve a ticket -> it is indexed -> a new ticket with different words gets
// it as a suggestion with a score -> the knowledge page finds it -> reopened, it is no longer suggested.
// UI 5177 -> API 8023 (own temporary database and vector store).
const UI = 'http://localhost:5177'
const API = 'http://127.0.0.1:8023'
const EMAIL = 'asha@example.com'
const tag = () => `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 5)}`

async function session(request: APIRequestContext) {
  const login = await request.post(`${API}/token`, { form: { username: EMAIL, password: process.env.E2E_PASSWORD ?? '' } })
  return { Authorization: `Bearer ${(await login.json()).access_token}` }
}

test('a resolved ticket is suggested for a similar new ticket and found by the knowledge search', async ({ page, request }) => {
  const headers = await session(request)
  const solvedTitle = `VPN disconnects every hour ${tag()}`
  const solved = await (await request.post(`${API}/tickets`, {
    headers, data: { title: solvedTitle, description: 'The remote VPN connection drops during video calls.' },
  })).json()
  for (const status of ['in_progress', 'resolved']) {
    expect((await request.patch(`${API}/tickets/${solved.id}/status`, { headers, data: { status } })).status()).toBe(200)
  }
  // Indexing runs after the response (background task); wait until the search can see it.
  await expect.poll(async () => {
    const found = await (await request.get(`${API}/knowledge/search`, { headers, params: { q: solvedTitle, limit: '10' } })).json()
    return found.items.map((i: { ticket_id: number }) => i.ticket_id)
  }, { timeout: 15_000 }).toContain(solved.id)

  const newTitle = `Remote connection keeps dropping ${tag()}`
  await request.post(`${API}/tickets`, { headers, data: { title: newTitle, description: 'My VPN session falls over while I am in meetings.' } })

  await page.goto(`${UI}/`)
  await page.getByLabel('Email').fill(EMAIL)
  await page.getByLabel('Password').fill(process.env.E2E_PASSWORD ?? '')
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await page.getByRole('link', { name: newTitle }).click()
  const panel = page.getByRole('region', { name: 'Similar resolved tickets' })
  const first = panel.getByRole('listitem').first()
  await expect(first.getByRole('link', { name: solvedTitle })).toBeVisible()
  await expect(first.getByText(/^Similarity \d+%$/)).toBeVisible()
  expect(await panel.getByRole('listitem').count()).toBeLessThanOrEqual(3)
  await page.screenshot({ path: process.env.E2E_SHOTS ? `${process.env.E2E_SHOTS}/kb-similar.png` : 'test-results/kb-similar.png', fullPage: true })

  await page.getByRole('link', { name: 'Knowledge base' }).click()
  await page.getByLabel('Describe the problem').fill('vpn drops when I am on a video call')
  await page.getByRole('button', { name: 'Search' }).click()
  const results = page.getByRole('region', { name: 'Suggestions' })
  await expect(results.getByRole('link', { name: solvedTitle })).toBeVisible()
  await expect(results.getByText('Model: all-MiniLM-L6-v2')).toBeVisible()

  // Reopened: it leaves the knowledge base.
  expect((await request.patch(`${API}/tickets/${solved.id}/status`, { headers, data: { status: 'in_progress' } })).status()).toBe(200)
  await expect.poll(async () => {
    const found = await (await request.get(`${API}/knowledge/search`, { headers, params: { q: solvedTitle, limit: '10' } })).json()
    return found.items.map((i: { ticket_id: number }) => i.ticket_id)
  }, { timeout: 15_000 }).not.toContain(solved.id)
})
