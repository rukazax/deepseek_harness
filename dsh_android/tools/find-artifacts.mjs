import pc from '/usr/lib/node_modules/@playwright/mcp/node_modules/playwright-core/index.js';
const TOKEN = process.env.DSH_TOKEN, BASE = 'http://127.0.0.1:3080';
const b = await pc.chromium.launch({ headless: true, channel: 'chrome', args: ['--no-sandbox'] });
const ctx = await b.newContext({ viewport: { width: 353, height: 792 }, deviceScaleFactor: 3, isMobile: true, hasTouch: true, ignoreHTTPSErrors: true });
const p = await ctx.newPage();
await p.goto(`${BASE}/?token=${TOKEN}`, { waitUntil: 'networkidle' }).catch(() => {});
await p.waitForTimeout(3000);
const r = await p.evaluate(() => {
  const out = [];
  const walk = (el) => {
    for (const c of el.querySelectorAll('*')) {
      const txt = (c.textContent || '').trim();
      if (txt === 'Артефакты' || txt.startsWith('Артефакты')) {
        let n = c, chain = [];
        for (let i = 0; i < 6 && n; i++) {
          const b = n.getBoundingClientRect(), cs = getComputedStyle(n);
          chain.push({ tag: n.tagName.toLowerCase(), cls: (n.className || '').toString().slice(0, 60),
            slot: n.getAttribute('data-slot'), testid: n.getAttribute('data-testid'),
            pos: cs.position, z: cs.zIndex, rect: [Math.round(b.x), Math.round(b.y), Math.round(b.width), Math.round(b.height)] });
          n = n.parentElement;
        }
        out.push(chain);
      }
    }
  };
  walk(document.body);
  return out.slice(0, 3);
});
console.log(JSON.stringify(r, null, 1));
await b.close();
