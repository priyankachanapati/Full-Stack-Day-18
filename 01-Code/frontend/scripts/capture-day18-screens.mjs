/* eslint-disable no-console -- a command-line script: its console output is the result */
// Day 18: screenshots of the running Compose stack (app, Grafana dashboard, Jaeger trace).
// Usage (from 01-Code/frontend):  OUT=<folder> node scripts/capture-day18-screens.mjs
// Reads SEED_PASSWORD and GRAFANA_ADMIN_PASSWORD from the environment (set from ../.env by the caller);
// nothing secret is printed or photographed (no login page is captured).
import { chromium } from '@playwright/test'

const out = process.env.OUT ?? '.'
const web = `http://127.0.0.1:${process.env.WEB_PORT ?? 8090}`
const grafana = `http://127.0.0.1:${process.env.GRAFANA_PORT ?? 3300}`
const jaeger = `http://127.0.0.1:${process.env.JAEGER_PORT ?? 16686}`
const need = (name) => {
  if (!process.env[name]) throw new Error(`${name} is not set`)
  return process.env[name]
}

const browser = await chromium.launch()
try {
  // 1) The application served by the web container, signed in as the seeded agent.
  const app = await browser.newPage({ viewport: { width: 1440, height: 900 } })
  await app.goto(web)
  await app.getByLabel(/email/i).fill('chen@example.com')
  await app.getByLabel(/password/i).fill(need('SEED_PASSWORD'))
  await app.getByRole('button', { name: /sign in/i }).click()
  await app.getByRole('heading', { level: 1 }).first().waitFor()
  await app.waitForLoadState('networkidle')
  await app.screenshot({ path: `${out}/30-docker-app-running-in-compose.png` })
  await app.close()

  // 2) Grafana dashboard (provisioned from deploy/grafana/dashboards/ticket-app.json).
  const page = await browser.newPage({ viewport: { width: 1600, height: 1760 } })
  await page.goto(`${grafana}/login`)
  await page.locator('input[name="user"]').fill('admin')
  await page.locator('input[name="password"]').fill(need('GRAFANA_ADMIN_PASSWORD'))
  await page.locator('button[type="submit"]').click()
  await page.waitForURL((url) => !url.pathname.startsWith('/login'))
  const dash = `${grafana}/d/ticket-app-ops/?orgId=1&from=now-20m&to=now&timezone=utc&kiosk`
  await page.goto(dash)
  await page.waitForTimeout(8000) // panels query Prometheus and Postgres
  await page.screenshot({ path: `${out}/50-grafana-dashboard-full.png` })
  await page.close()

  // 3) Jaeger: the latest AI triage trace, LLM span opened.
  const query = new URLSearchParams({
    service: 'ticket-api',
    operation: 'POST /tickets/{ticket_id}/triage',
    limit: '1',
    lookback: '2h',
  })
  const traces = await (await fetch(`${jaeger}/api/traces?${query}`)).json()
  const traceId = traces.data[0].traceID
  const trace = await browser.newPage({ viewport: { width: 1600, height: 1250 } })
  await trace.goto(`${jaeger}/trace/${traceId}`)
  await trace.getByText('chat openai/gpt-oss-20b').first().waitFor()
  await trace.getByText('chat openai/gpt-oss-20b').first().click()
  await trace.waitForTimeout(1000)
  const tags = trace.getByText(/^Tags/).first()
  if (await tags.count()) await tags.click()
  await trace.waitForTimeout(1000)
  await trace.screenshot({ path: `${out}/54-jaeger-llm-span-tokens-latency.png` })
  console.log(`trace ${traceId}`)
  await trace.close()
} finally {
  await browser.close()
}
