import pc from '/usr/lib/node_modules/@playwright/mcp/node_modules/playwright-core/index.js';
import fs from 'node:fs';
const TOKEN = process.env.DSH_TOKEN, BASE = 'http://127.0.0.1:3080';
const JS = fs.readFileSync(new URL('../assets/android-adapt.js', import.meta.url), 'utf8');
const cases = [['outer-353', 353, 792], ['inner-718', 718, 781], ['inner-781', 781, 718]];
const b = await pc.chromium.launch({ headless: true, channel: 'chrome', args: ['--no-sandbox'] });
const report = {};
for (const [name, w, h] of cases) {
  const ctx = await b.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 3, isMobile: true, hasTouch: true, ignoreHTTPSErrors: true });
  await ctx.addInitScript(() => {
    window.__theme = [];
    window.DshAndroid = { setTheme: (c, d) => window.__theme.push([c, d]), platform: () => 'test' };
  });
  const page = await ctx.newPage();
  const errors = [];
  page.on('console', m => { if (m.type() === 'error') errors.push(m.text().slice(0, 120)); });
  page.on('pageerror', e => errors.push('pageerror: ' + String(e).slice(0, 120)));
  await page.goto(`${BASE}/?token=${TOKEN}`, { waitUntil: 'networkidle' }).catch(() => {});
  await page.waitForTimeout(2500);
  const before = await page.evaluate(() => {
    const els = [...document.querySelectorAll('button, a[href], [role=button]')].filter(e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; });
    return { total: els.length, small: els.filter(e => { const r = e.getBoundingClientRect(); return r.width < 40 || r.height < 40; }).length };
  });
  await page.evaluate(JS);
  await page.waitForTimeout(800);
  const after = await page.evaluate(() => {
    const els = [...document.querySelectorAll('button, a[href], [role=button]')].filter(e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; });
    const hit = els.filter(e => e.classList.contains('dsh-hit'));
    const de = document.documentElement;
    const meta = document.querySelector('meta[name=viewport]');
    return {
      total: els.length,
      small: els.filter(e => { const r = e.getBoundingClientRect(); return r.width < 40 || r.height < 40; }).length,
      inflated: hit.length,
      wide: de.classList.contains('dsh-wide'),
      hOverflow: de.scrollWidth - de.clientWidth,
      meta: meta ? meta.getAttribute('content') : null,
      css: !!document.getElementById('dsh-android-style'),
      theme: window.__theme.slice(-1)[0] || null,
      scrollbarsHidden: getComputedStyle(de).scrollbarWidth,
    };
  });
  report[name] = { before, after, errors: errors.slice(0, 4) };
  await page.screenshot({ path: `shots/adapt-${name}.png` });
  await ctx.close();
}
console.log(JSON.stringify(report, null, 1));
await b.close();
