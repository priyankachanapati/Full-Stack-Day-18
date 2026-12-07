import { expect, test, type APIRequestContext, type Page } from '@playwright/test'

// Day 16: the three required flows. UI 5177 -> API 8023 with its own temporary database.
// Each test creates its own ticket with a unique title, so tests never depend on each other.
// The database is created for the run and discarded afterwards (E2E_DIR), so nothing needs deleting.
const UI = 'http://localhost:5177'
const API = 'http://127.0.0.1:8023'
const EMAIL = 'asha@example.com'

const unique = (label: string) => `${label} ${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`

const shot = (page: Page, name: string) =>
  process.env.E2E_SHOTS ? page.screenshot({ path: `${process.env.E2E_SHOTS}/${name}.png`, fullPage: true }) : undefined

async function signIn(page: Page) {
  await page.goto(`${UI}/`)
  await page.getByLabel('Email').fill(EMAIL)
  await page.getByLabel('Password').fill(process.env.E2E_PASSWORD ?? '')
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Sign out' })).toBeVisible()
}

/** The access token lives in memory only (Day 12 security rule), so a reload signs the person
 *  out. "Survives a reload" therefore means: reload, sign in again, open the ticket, check it. */
async function reloadAndReopen(page: Page, title: string) {
  await page.reload()
  await signIn(page)
  await page.getByRole('link', { name: title }).click()
  await expect(page.getByRole('heading', { level: 1, name: title })).toBeVisible()
}

/** Opens a ticket the way a person does: from the list. */
async function openFromList(page: Page, title: string) {
  await page.getByRole('link', { name: title }).click()
  await expect(page.getByRole('heading', { level: 1, name: title })).toBeVisible()
}

/** API setup: a ticket that belongs to the signed-in employee, created without the UI. */
async function apiTicket(request: APIRequestContext, title: string, priority = 'medium') {
  const login = await request.post(`${API}/token`, { form: { username: EMAIL, password: process.env.E2E_PASSWORD ?? '' } })
  const { access_token } = await login.json()
  const headers = { Authorization: `Bearer ${access_token}` }
  const created = await request.post(`${API}/tickets`, { headers, data: { title, description: 'Created by the test setup.', priority } })
  expect(created.status()).toBe(201)
  return { ticket: await created.json(), headers }
}

test('flow 1 – create: a new ticket is saved and shown in the list and on its own page', async ({ page }) => {
  const title = unique('Docking station flickers')
  await signIn(page)
  await page.getByRole('textbox', { name: 'Title' }).fill(title)
  await page.getByRole('textbox', { name: 'Description' }).fill('The external screen goes black every minute.')
  await page.getByLabel('Priority', { exact: true }).selectOption('high')
  await page.getByRole('button', { name: 'Create ticket' }).click()

  const created = page.getByText('Ticket created:')
  await expect(created).toBeVisible()
  await expect(created.getByRole('link', { name: title })).toBeVisible()
  const card = page.getByRole('article').filter({ hasText: title })
  await expect(card.getByText('open', { exact: true })).toBeVisible()
  await expect(card.getByText('high', { exact: true })).toBeVisible()
  await shot(page, '50-e2e-flow1-created-in-list')

  await created.getByRole('link', { name: title }).click()
  await expect(page.getByRole('heading', { level: 1, name: title })).toBeVisible()
  const details = page.getByRole('region', { name: 'Details' })
  await expect(details.getByText('The external screen goes black every minute.')).toBeVisible()
  await expect(details.getByText('Asha Example')).toBeVisible()
  await reloadAndReopen(page, title)
  await expect(page.getByRole('region', { name: 'Details' }).getByText('high', { exact: true })).toBeVisible()
})

test('flow 2 – update: edited title and priority are saved and survive a reload', async ({ page, request }) => {
  const { ticket, headers } = await apiTicket(request, unique('Keyboard missing keys'), 'low')
  const newTitle = unique('Keyboard missing E and R keys')
  await signIn(page)
  await openFromList(page, ticket.title)

  await page.getByRole('button', { name: 'Edit title, description or priority' }).click()
  const form = page.getByRole('form', { name: 'Edit ticket' })
  await form.getByLabel('Ticket title').fill(newTitle)
  await form.getByLabel('Ticket priority').selectOption('high')
  await form.getByRole('button', { name: 'Save changes' }).click()
  await expect(form.getByText('Ticket saved.')).toBeVisible()
  await expect(page.getByRole('heading', { level: 1, name: newTitle })).toBeVisible()
  const details = page.getByRole('region', { name: 'Details' })
  await expect(details.getByText('high', { exact: true })).toBeVisible()
  await shot(page, '51-e2e-flow2-updated')

  await reloadAndReopen(page, newTitle)
  await expect(page.getByRole('region', { name: 'Details' }).getByText('high', { exact: true })).toBeVisible()
  const stored = await (await request.get(`${API}/tickets/${ticket.id}`, { headers })).json()
  expect([stored.title, stored.priority, stored.description]).toEqual([newTitle, 'high', 'Created by the test setup.'])
})

test('flow 3 – close: the ticket goes through the workflow to closed, and stays closed after a reload', async ({ page, request }) => {
  const { ticket, headers } = await apiTicket(request, unique('Printer jams'))
  await signIn(page)
  await openFromList(page, ticket.title)
  const details = page.getByRole('region', { name: 'Details' })

  for (const [status, label] of [['in_progress', 'in progress'], ['resolved', 'resolved'], ['closed', 'closed']]) {
    await page.getByLabel('New status').selectOption(status)
    await page.getByRole('button', { name: 'Update status' }).click()
    await expect(page.getByText(`Status changed to ${label}.`)).toBeVisible()
    await expect(details.getByText(label, { exact: true })).toBeVisible()
  }
  await expect(page.getByText('This ticket is closed. No status changes are available.')).toBeVisible()
  await shot(page, '52-e2e-flow3-closed')

  await reloadAndReopen(page, ticket.title)
  await expect(page.getByRole('region', { name: 'Details' }).getByText('closed', { exact: true })).toBeVisible()
  await expect(page.getByLabel('New status')).toHaveCount(0)
  const stored = await (await request.get(`${API}/tickets/${ticket.id}`, { headers })).json()
  expect([stored.status, stored.allowed_transitions]).toEqual(['closed', []])
})
