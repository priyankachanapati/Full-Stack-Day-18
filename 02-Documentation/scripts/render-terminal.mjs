// Day 18: renders real terminal output (with ANSI colours) as a PNG, for CI evidence when the GitHub web UI
// cannot be screenshotted (private repo, no signed-in browser in the session). The text is not edited.
// Usage (from 01-Code/frontend, copied as a local file): node render.tmp.mjs <in.ansi> <out.png> "<command shown>"
import { chromium } from '@playwright/test'
import { readFileSync } from 'node:fs'

const [input, output, command] = process.argv.slice(2)
const colours = { 30: '#666', 31: '#ff6b6b', 32: '#5fd75f', 33: '#e5c07b', 34: '#61afef', 35: '#c678dd', 36: '#56b6c2', 37: '#ddd', 90: '#888' }
const esc = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
let open = 0
const html = esc(readFileSync(input, 'utf8')).replace(/\x1b\[([0-9;]*)m/g, (_, codes) => {
  let out = '</span>'.repeat(open); open = 0
  for (const c of codes.split(';').map(Number)) {
    if (colours[c]) { out += `<span style="color:${colours[c]}">`; open++ }
    else if (c === 1) { out += '<span style="font-weight:bold">'; open++ }
    else if (c === 2) { out += '<span style="opacity:.7">'; open++ }
  }
  return out
}).replace(/\x1b\[[0-9;?]*[A-Za-z]/g, '') + '</span>'.repeat(open)
const page = await (await chromium.launch()).newPage({ viewport: { width: 1180, height: 200 }, deviceScaleFactor: 2 })
await page.setContent(`<body style="margin:0;background:#1e1e1e"><div style="font:13px/1.45 Menlo,monospace;color:#ddd;padding:14px 18px;white-space:pre-wrap">`
  + `<div style="color:#9cdcfe">$ ${esc(command)}</div>${html}</div></body>`)
await page.screenshot({ path: output, fullPage: true })
await page.context().browser().close()
