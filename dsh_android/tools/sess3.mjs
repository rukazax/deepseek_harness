import pc from '/usr/lib/node_modules/@playwright/mcp/node_modules/playwright-core/index.js';
const TOKEN = process.env.DSH_TOKEN, BASE = 'http://127.0.0.1:3080';
const b = await pc.chromium.launch({ headless: true, channel: 'chrome', args: ['--no-sandbox'] });
const p = await (await b.newContext({ viewport: { width: 1200, height: 900 }, ignoreHTTPSErrors: true })).newPage();
await p.goto(`${BASE}/?token=${TOKEN}`, { waitUntil: 'networkidle' }).catch(()=>{});
await p.waitForTimeout(4000);
const raw = await p.evaluate(async () => {
  const r = await fetch('/api/session/list', { method: 'POST', headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ type: 'client-request', rpcId: 'probe-2', method: 'session/list', payload: { args: { _request: {} } } }) });
  return (await r.text()).slice(0, 1200);
});
console.log('RAW', raw);
const side = await p.evaluate(() => {
  const el = document.querySelector('[data-slot="sidebar"]');
  return el ? el.innerText.slice(0, 400) : 'no sidebar';
});
console.log('SIDEBAR', JSON.stringify(side));
await b.close();
