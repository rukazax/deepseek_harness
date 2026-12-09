import pc from '/usr/lib/node_modules/@playwright/mcp/node_modules/playwright-core/index.js';
import fs from 'node:fs';
const TOKEN = process.env.DSH_TOKEN, BASE = 'http://127.0.0.1:3080';
const JS = fs.readFileSync(new URL('../assets/android-adapt.js', import.meta.url), 'utf8');
const b = await pc.chromium.launch({ headless: true, channel: 'chrome', args: ['--no-sandbox'] });
const ctx = await b.newContext({ viewport: { width: 400, height: 800 }, ignoreHTTPSErrors: true });
await ctx.addInitScript(() => { window.__opened = []; window.DshAndroid = { openInBrowser: u => window.__opened.push(u), setTheme(){} }; });
const p = await ctx.newPage();
await p.goto(`${BASE}/?token=${TOKEN}`, { waitUntil: 'networkidle' }).catch(()=>{});
await p.waitForTimeout(2000);
const r = await p.evaluate((js) => {
  eval(js);
  window.open('/_auth/auto?k=abc&next=/browser/', '_blank');
  window.open('/browser/', '_blank');
  let other = null;
  try { other = window.open('https://example.com', '_blank'); } catch (e) { other = 'err'; }
  return { opened: window.__opened, otherWasHandled: other !== null };
}, JS);
console.log(JSON.stringify(r, null, 1));
await b.close();
