import pc from '/usr/lib/node_modules/@playwright/mcp/node_modules/playwright-core/index.js';
const TOKEN = process.env.DSH_TOKEN, BASE = 'http://127.0.0.1:3080';
const b = await pc.chromium.launch({ headless: true, channel: 'chrome', args: ['--no-sandbox'] });
const p = await (await b.newContext({ viewport: { width: 1200, height: 900 }, ignoreHTTPSErrors: true })).newPage();
await p.goto(`${BASE}/?token=${TOKEN}`, { waitUntil: 'networkidle' }).catch(()=>{});
await p.waitForTimeout(3500);
const before = await p.evaluate(() => localStorage.getItem('dsh.sessions.current'));
const target = await p.evaluate(async () => {
  const r = await fetch('/api/session/list', { method: 'POST', headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ type: 'client-request', rpcId: 'p3', method: 'session/list', payload: { args: { _request: {} } } }) });
  const j = await r.json();
  const items = j.result?.value?.items || [];
  const other = items.find(i => i.sessionId !== JSON.parse(localStorage.getItem('dsh.sessions.current') || '{}').sessionId);
  return other ? { id: other.sessionId, title: other.projections?.values?.title } : null;
});
console.log('BEFORE', before, 'TARGET', JSON.stringify(target));
if (target) {
  await p.evaluate(t => localStorage.setItem('dsh.sessions.current', JSON.stringify({ sessionId: t })), target.id);
  await p.reload({ waitUntil: 'networkidle' }).catch(()=>{});
  await p.waitForTimeout(3000);
  const after = await p.evaluate(() => localStorage.getItem('dsh.sessions.current'));
  const head = await p.evaluate(() => document.body.innerText.slice(0, 200));
  console.log('AFTER', after, 'HEAD', JSON.stringify(head));
}
await b.close();
