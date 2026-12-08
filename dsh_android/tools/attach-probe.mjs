import pc from '/usr/lib/node_modules/@playwright/mcp/node_modules/playwright-core/index.js';
const TOKEN = process.env.DSH_TOKEN, BASE = 'http://127.0.0.1:3080';
const b = await pc.chromium.launch({ headless: true, channel: 'chrome', args: ['--no-sandbox'] });
const ctx = await b.newContext({ viewport: { width: 900, height: 900 }, ignoreHTTPSErrors: true });
const p = await ctx.newPage();
await p.goto(`${BASE}/?token=${TOKEN}`, { waitUntil: 'networkidle' }).catch(()=>{});
await p.waitForTimeout(3500);
const sessions = await p.evaluate(async () => {
  const r = await fetch('/api/session/list', { method: 'POST', headers: { 'content-type': 'application/json' }, body: '{}' });
  const j = await r.json();
  return { status: r.status, keys: Object.keys(j), sample: JSON.stringify(j).slice(0, 700) };
}).catch(e => ({ error: String(e) }));
console.log('SESSIONS', JSON.stringify(sessions).slice(0, 900));

const attach = await p.evaluate(async () => {
  const inputs = [...document.querySelectorAll('input[type=file]')].map(i => ({ accept: i.accept, multiple: i.multiple, cls: (i.className||'').slice(0,40) }));
  const ta = document.querySelector('[contenteditable="true"]') || document.querySelector('textarea');
  const dt = new DataTransfer();
  dt.items.add(new File([new Uint8Array([1,2,3,4])], 'probe.txt', { type: 'text/plain' }));
  let changed = false;
  const input = document.querySelector('input[type=file]');
  if (input) {
    try { input.files = dt.files; input.dispatchEvent(new Event('change', { bubbles: true })); changed = true; } catch (e) { changed = 'err: ' + e; }
  }
  let pasteOk = false;
  if (ta) {
    try {
      const ev = new ClipboardEvent('paste', { bubbles: true, cancelable: true, clipboardData: dt });
      ta.dispatchEvent(ev); pasteOk = true;
    } catch (e) { pasteOk = 'err: ' + e; }
  }
  await new Promise(r => setTimeout(r, 1200));
  const chips = [...document.querySelectorAll('[data-slot*="attachment"], [class*="attachment"], [class*="file-chip"], [class*="upload"]')].map(e => (e.innerText||'').slice(0,30));
  return { inputs, composer: ta ? ta.tagName : null, changed, pasteOk, chips: chips.slice(0,5), bodyTail: document.body.innerText.slice(-300) };
});
console.log('ATTACH', JSON.stringify(attach).slice(0, 1200));
await b.close();
