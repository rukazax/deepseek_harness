import pc from '/usr/lib/node_modules/@playwright/mcp/node_modules/playwright-core/index.js';
const TOKEN = process.env.DSH_TOKEN, BASE = 'http://127.0.0.1:3080';
const b = await pc.chromium.launch({ headless: true, channel: 'chrome', args: ['--no-sandbox'] });
const page = await (await b.newContext({ ignoreHTTPSErrors: true })).newPage();
await page.goto(`${BASE}/?token=${TOKEN}`, { waitUntil: 'networkidle' }).catch(()=>{});
await page.waitForTimeout(3000);
await page.setViewportSize({ width: 353, height: 792 });
await page.waitForTimeout(500);
const r = await page.evaluate(() => {
  const frame = document.querySelector('[data-rightbar-collapsed]');
  const kids = frame ? [...frame.children].map(c => ({ cls: (c.className||'').toString().slice(0,40), slots: [...c.querySelectorAll('[data-slot]')].map(s => s.getAttribute('data-slot')).slice(0,12), rect: (()=>{const b=c.getBoundingClientRect();return [Math.round(b.width),Math.round(b.height)]})() })) : [];
  const buttons = [...document.querySelectorAll('button,[role=button]')].slice(0, 40).map(e => {
    const b = e.getBoundingClientRect();
    return { label: (e.getAttribute('aria-label') || e.getAttribute('title') || e.innerText || '').trim().slice(0, 40), w: Math.round(b.width), h: Math.round(b.height), x: Math.round(b.x), y: Math.round(b.y) };
  });
  const inputs = [...document.querySelectorAll('textarea,input')].map(e => { const b=e.getBoundingClientRect(); return { tag: e.tagName, ph: (e.placeholder||'').slice(0,40), w: Math.round(b.width), h: Math.round(b.height), y: Math.round(b.y) }; });
  return { kids, buttons, inputs, cols: frame ? getComputedStyle(frame).gridTemplateColumns : null, bodyH: document.body.getBoundingClientRect().height };
});
console.log(JSON.stringify(r, null, 1));
await b.close();
