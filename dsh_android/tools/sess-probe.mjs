import pc from '/usr/lib/node_modules/@playwright/mcp/node_modules/playwright-core/index.js';
const TOKEN = process.env.DSH_TOKEN, BASE = 'http://127.0.0.1:3080';
const b = await pc.chromium.launch({ headless: true, channel: 'chrome', args: ['--no-sandbox'] });
const ctx = await b.newContext({ viewport: { width: 1000, height: 900 }, ignoreHTTPSErrors: true });
const p = await ctx.newPage();
const bodies = [];
p.on('request', r => { if (r.url().includes('/api/session/list')) bodies.push(r.postData()); });
await p.goto(`${BASE}/?token=${TOKEN}`, { waitUntil: 'networkidle' }).catch(()=>{});
await p.waitForTimeout(4000);
console.log('BODY:', (bodies[0] || '').slice(0, 400));
const url0 = p.url();
// список сессий из DOM: строки сайдбара
const rows = await p.evaluate(() => [...document.querySelectorAll('[data-slot*="session.row"], [data-slot*="workspaces.session"]')]
  .map(e => ({ slot: e.getAttribute('data-slot'), text: (e.innerText||'').trim().slice(0,50), id: e.getAttribute('data-session-id') })).slice(0, 8));
console.log('ROWS:', JSON.stringify(rows).slice(0, 600));
// клик по первой сессии -> URL
const clicked = await p.evaluate(() => {
  const row = document.querySelector('[data-slot*="session.row"]');
  if (!row) return null;
  row.click(); return true;
});
await p.waitForTimeout(1500);
console.log('URL0:', url0, 'URL1:', p.url(), 'clicked:', clicked);
await b.close();
