import pc from '/usr/lib/node_modules/@playwright/mcp/node_modules/playwright-core/index.js';
const TOKEN = process.env.DSH_TOKEN, BASE = 'http://127.0.0.1:3080';
const b = await pc.chromium.launch({ headless: true, channel: 'chrome', args: ['--no-sandbox'] });
const ctx = await b.newContext({ viewport: { width: 353, height: 792 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true, ignoreHTTPSErrors: true });
const p = await ctx.newPage();
await p.goto(`${BASE}/?token=${TOKEN}`, { waitUntil: 'networkidle' }).catch(() => {});
await p.waitForTimeout(3000);
console.log(JSON.stringify(await p.evaluate(() => {
  const d = document.querySelector('.dsx-dock');
  if (!d) return null;
  const info = (e) => { const b = e.getBoundingClientRect(); return { tag: e.tagName.toLowerCase(), cls: (e.className||'').toString().slice(0,40), text: (e.innerText||'').trim().slice(0,30), rect: [Math.round(b.x),Math.round(b.y),Math.round(b.width),Math.round(b.height)] }; };
  return { dock: info(d), html: d.outerHTML.slice(0, 600), parent: d.parentElement ? info(d.parentElement) : null };
}), null, 1));
await b.close();
