import pc from '/usr/lib/node_modules/@playwright/mcp/node_modules/playwright-core/index.js';
const TOKEN = process.env.DSH_TOKEN, BASE = 'http://127.0.0.1:3080';
const b = await pc.chromium.launch({ headless: true, channel: 'chrome', args: ['--no-sandbox'] });
const page = await (await b.newContext({ ignoreHTTPSErrors: true })).newPage();
await page.goto(`${BASE}/?token=${TOKEN}`, { waitUntil: 'networkidle' }).catch(()=>{});
await page.waitForTimeout(2500);
await page.setViewportSize({ width: 353, height: 792 });
await page.waitForTimeout(600);
const res = await page.evaluate(() => {
  const out = [];
  const rec = (root, depth) => {
    for (const el of root.querySelectorAll('*')) {
      if (depth > 3) break;
      if (el.shadowRoot) {
        const r = el.getBoundingClientRect();
        out.push({ host: el.tagName.toLowerCase(), cls: (el.className||'').toString().slice(0,50), rect: [Math.round(r.x),Math.round(r.y),Math.round(r.width),Math.round(r.height)], kids: [...el.shadowRoot.children].map(k => k.tagName.toLowerCase() + '.' + (k.className||'').toString().slice(0,40)).slice(0,10) });
        rec(el.shadowRoot, depth + 1);
      }
    }
  };
  rec(document, 0);
  return out.slice(0, 15);
});
console.log(JSON.stringify(res, null, 1));
await b.close();
