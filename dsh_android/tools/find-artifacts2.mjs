import pc from '/usr/lib/node_modules/@playwright/mcp/node_modules/playwright-core/index.js';
const TOKEN = process.env.DSH_TOKEN, BASE = 'http://127.0.0.1:3080';
const b = await pc.chromium.launch({ headless: true, channel: 'chrome', args: ['--no-sandbox'] });
const ctx = await b.newContext({ viewport: { width: 353, height: 792 }, deviceScaleFactor: 3, isMobile: true, hasTouch: true, ignoreHTTPSErrors: true });
const p = await ctx.newPage();
await p.goto(`${BASE}/?token=${TOKEN}`, { waitUntil: 'networkidle' }).catch(() => {});
await p.waitForTimeout(3500);
const r = await p.evaluate(() => {
  const hits = [];
  for (const el of document.querySelectorAll('body *')) {
    const t = (el.textContent || '');
    if (!/Артефакт/i.test(t)) continue;
    const b = el.getBoundingClientRect();
    if (b.width === 0) continue;
    hits.push({ tag: el.tagName.toLowerCase(), cls: (el.className||'').toString().slice(0,50), slot: el.getAttribute('data-slot'),
      text: t.trim().slice(0,40), rect: [Math.round(b.x),Math.round(b.y),Math.round(b.width),Math.round(b.height)],
      kids: el.children.length });
  }
  const overlay = document.querySelector('[data-slot="shell.overlay"]');
  const ovKids = overlay ? [...overlay.children].map(c => ({ tag: c.tagName.toLowerCase(), cls: (c.className||'').toString().slice(0,50), slot: c.getAttribute('data-slot'), rect: (()=>{const b=c.getBoundingClientRect();return [Math.round(b.x),Math.round(b.y),Math.round(b.width),Math.round(b.height)]})() })) : null;
  return { hits: hits.slice(0, 8), overlayKids: ovKids, bodyLen: document.body.innerText.length };
});
console.log(JSON.stringify(r, null, 1));
await b.close();
