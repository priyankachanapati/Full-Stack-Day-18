// Day 18 demo recording of the running Docker Compose stack (web 8090, Grafana 3300, Jaeger 16686), no captions.
// Usage (from 01-Code/frontend; copy as a local file so @playwright/test resolves):
//   cp ../../02-Documentation/demo/record-demo.mjs record-demo.tmp.mjs
//   (set -a; . ../.env; set +a; node record-demo.tmp.mjs <video-dir>)
// SEED_PASSWORD and GRAFANA_ADMIN_PASSWORD come from the environment; no login form with a password is filmed
// for Grafana (the session cookie is obtained with an API request), the app's password field shows dots only.
import { chromium } from '@playwright/test'

const [videoDir] = process.argv.slice(2)
const WEB = 'http://127.0.0.1:8090'
const GRAFANA = 'http://127.0.0.1:3300'
const JAEGER = 'http://127.0.0.1:16686'
const browser = await chromium.launch()
const context = await browser.newContext({
  viewport: { width: 1280, height: 800 },
  recordVideo: { dir: videoDir, size: { width: 1280, height: 800 } },
})
const page = await context.newPage()
const pause = (s) => page.waitForTimeout(s * 1000)
const typeSlow = async (locator, text) => { await locator.click(); await locator.pressSequentially(text, { delay: 40 }) }
const scrollBy = async (y, s = 2) => { await page.mouse.wheel(0, y); await pause(s) }

// 1. The app served by the web container: sign in as the agent
await page.goto(WEB)
await pause(1.5)
await typeSlow(page.getByLabel('Email'), 'chen@example.com')
await page.getByLabel('Password').fill(process.env.SEED_PASSWORD)
await pause(0.8)
await page.getByRole('button', { name: 'Sign in', exact: true }).click()
await page.getByRole('heading', { name: 'Support tickets' }).waitFor()
await pause(4)

// 2. Create a ticket and ask the AI for a triage suggestion (real model call -> trace + llm_usage row)
await typeSlow(page.getByRole('textbox', { name: 'Title' }), 'Laptop fan is very loud and the laptop gets hot')
await typeSlow(page.getByRole('textbox', { name: 'Description' }), 'Since yesterday the fan runs at full speed even with only the browser open.')
await pause(1)
await page.getByRole('button', { name: 'Create ticket' }).click()
await pause(2)
await page.getByRole('link', { name: 'Laptop fan is very loud and the laptop gets hot' }).first().click()
await page.getByRole('heading', { level: 1, name: 'Laptop fan is very loud and the laptop gets hot' }).waitFor()
await pause(2)
const triage = page.getByRole('region', { name: 'Triage' })
await triage.scrollIntoViewIfNeeded()
await pause(1.5)
await triage.getByRole('button', { name: /Suggest with AI|Ask the AI again/ }).click()
const suggestion = page.getByRole('complementary', { name: 'AI suggestion' })
await suggestion.waitFor({ timeout: 60000 })
await suggestion.evaluate((el) => el.scrollIntoView({ block: 'center', behavior: 'smooth' }))
await pause(6)

// 3. Health endpoint through the web container (database check)
await page.goto(`${WEB}/api/health`)
await pause(4)

// 4. Grafana dashboard (session cookie via the login API, so no password is typed on screen)
await context.request.post(`${GRAFANA}/login`, { data: { user: 'admin', password: process.env.GRAFANA_ADMIN_PASSWORD } })
await page.goto(`${GRAFANA}/d/ticket-app-ops/?orgId=1&from=now-30m&to=now&timezone=utc&kiosk`)
await pause(7)
await scrollBy(600, 4)
await scrollBy(600, 4)
await scrollBy(700, 6)

// 5. Jaeger: the trace of the triage just made (API -> database -> LLM span with tokens, latency, cost)
const query = new URLSearchParams({ service: 'ticket-api', operation: 'POST /tickets/{ticket_id}/triage', limit: '1', lookback: '1h' })
const traces = await (await fetch(`${JAEGER}/api/traces?${query}`)).json()
await page.goto(`${JAEGER}/trace/${traces.data[0].traceID}`)
await page.getByText('chat openai/gpt-oss-20b').first().waitFor()
await pause(4)
await page.getByText('chat openai/gpt-oss-20b').first().click()
await pause(1)
const tags = page.getByText(/^Tags/).first()
if (await tags.count()) await tags.click()
await pause(8)

await context.close()
await browser.close()
