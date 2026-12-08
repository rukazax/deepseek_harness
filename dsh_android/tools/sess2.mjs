import pc from '/usr/lib/node_modules/@playwright/mcp/node_modules/playwright-core/index.js';
const TOKEN = process.env.DSH_TOKEN, BASE = 'http://127.0.0.1:3080';
const b = await pc.chromium.launch({ headless: true, channel: 'chrome', args: ['--no-sandbox'] });
const ctx = await b.newContext({ viewport: { width: 1000, height: 900 }, ignoreHTTPSErrors: true });
const p = await ctx.newPage();
await p.goto(`${BASE}/?token=${TOKEN}`, { waitUntil: 'networkidle' }).catch(()=>{});
await p.waitForTimeout(3500);
const res = await p.evaluate(async () => {
  const r = await fetch('/api/session/list', { method: 'POST', headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ type: 'client-request', rpcId: 'probe-1', method: 'session/list', payload: { args: { _request: {} } } }) });
  const j = await r.json();
  const list = j?.result?.value?.sessions || j?.result?.sessions || [];
  return { ok: j?.result?.ok, n: Array.isArray(list) ? list.length : null,
           sample: (Array.isArray(list) ? list.slice(0,3) : j).toJSON ? null : (Array.isArray(list) ? list.slice(0,3) : j) };
});
console.log('LIST', JSON.stringify(res).slice(0, 800));
const cur = await p.evaluate(() => localStorage.getItem('dsh.sessions.current'));
console.log('CURRENT', cur);
await b.close();
