import pc from '/usr/lib/node_modules/@playwright/mcp/node_modules/playwright-core/index.js';
const b = await pc.chromium.launch({ headless: true, channel: 'chrome', args: ['--no-sandbox'] });
for (const [name, w, h] of [['phone', 353, 792], ['inner', 718, 781]]) {
  const ctx = await b.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 2, isMobile: true, hasTouch: true });
  const p = await ctx.newPage();
  const errs = [];
  p.on('pageerror', e => errs.push(String(e).slice(0, 80)));
  await p.goto('https://x1o.ru/dsh-app.html', { waitUntil: 'networkidle' });
  const m = await p.evaluate(() => ({
    overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
    h: document.documentElement.scrollHeight,
    btn: (() => { const a = document.querySelector('.dl'); const r = a.getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height), a.href]; })(),
    iconOk: document.querySelector('.head img').complete,
  }));
  console.log(name, JSON.stringify(m), 'errors:', errs.length);
  await p.screenshot({ path: `shots/page-${name}.png`, fullPage: true });
  await ctx.close();
}
await b.close();
