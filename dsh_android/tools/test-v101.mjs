import pc from '/usr/lib/node_modules/@playwright/mcp/node_modules/playwright-core/index.js';
import fs from 'node:fs';
const TOKEN = process.env.DSH_TOKEN, BASE = 'http://127.0.0.1:3080';
const JS = fs.readFileSync(new URL('../assets/android-adapt.js', import.meta.url), 'utf8');
const b = await pc.chromium.launch({ headless: true, channel: 'chrome', args: ['--no-sandbox'] });
const ctx = await b.newContext({ viewport: { width: 353, height: 792 }, deviceScaleFactor: 3, isMobile: true, hasTouch: true, colorScheme: 'light', ignoreHTTPSErrors: true });
await ctx.addInitScript(() => {
  window.__copied = null; window.__themeCalls = [];
  window.DshAndroid = {
    setTheme: (c, d) => window.__themeCalls.push([c, d]),
    isNight: () => true,
    copyText: (t) => { window.__copied = t; },
    readClipboard: () => 'PASTED-FROM-ANDROID',
    platform: () => 'test',
  };
});
const p = await ctx.newPage();
const errs = [];
p.on('pageerror', e => errs.push(String(e).slice(0, 100)));
await p.goto(`${BASE}/?token=${TOKEN}`, { waitUntil: 'networkidle' }).catch(() => {});
await p.waitForTimeout(2000);
const out = await p.evaluate(async (js) => {
  document.documentElement.dataset.dsThemeSource = 'system';
  document.body.removeAttribute('data-ds-dark-theme');
  eval(js);
  await new Promise(r => setTimeout(r, 300));
  const dark = document.body.hasAttribute('data-ds-dark-theme');
  const scheme = document.documentElement.style.colorScheme;
  let wrote = null, read = null, err = null;
  try { await navigator.clipboard.writeText('COPY-ЧЕРЕЗ-МОСТ'); wrote = window.__copied; } catch (e) { err = String(e); }
  try { read = await navigator.clipboard.readText(); } catch (e) { err = String(e); }
  const meta = document.querySelector('meta[name=viewport]').getAttribute('content');
  return { dark, scheme, wrote, read, err, meta, maxScale: /maximum-scale/.test(meta), themeCalls: window.__themeCalls.slice(-1) };
}, JS);
console.log(JSON.stringify(out, null, 1));
console.log('page errors:', errs.slice(0, 3));
await b.close();
