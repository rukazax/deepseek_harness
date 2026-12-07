import pc from '/usr/lib/node_modules/@playwright/mcp/node_modules/playwright-core/index.js';
const TOKEN = process.env.DSH_TOKEN, BASE = 'http://127.0.0.1:3080';
const b = await pc.chromium.launch({ headless: true, channel: 'chrome', args: ['--no-sandbox'] });
for (const scheme of ['light', 'dark']) {
  const ctx = await b.newContext({ viewport: { width: 353, height: 792 }, colorScheme: scheme, deviceScaleFactor: 2, isMobile: true, hasTouch: true, ignoreHTTPSErrors: true });
  const p = await ctx.newPage();
  await p.goto(`${BASE}/?token=${TOKEN}`, { waitUntil: 'networkidle' }).catch(() => {});
  await p.waitForTimeout(2500);
  const r = await p.evaluate(() => {
    const ls = {};
    for (let i = 0; i < localStorage.length; i++) { const k = localStorage.key(i); ls[k] = (localStorage.getItem(k) || '').slice(0, 40); }
    return {
      mq: matchMedia('(prefers-color-scheme: dark)').matches,
      bodyAttrs: [...document.body.attributes].map(a => a.name + '=' + a.value.slice(0, 20)),
      htmlAttrs: [...document.documentElement.attributes].map(a => a.name + '=' + a.value.slice(0, 20)),
      bg: getComputedStyle(document.body).backgroundColor,
      colorScheme: getComputedStyle(document.documentElement).colorScheme,
      ls,
    };
  });
  console.log(scheme, JSON.stringify(r));
  await ctx.close();
}
await b.close();
