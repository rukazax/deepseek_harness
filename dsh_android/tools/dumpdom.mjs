import pc from '/usr/lib/node_modules/@playwright/mcp/node_modules/playwright-core/index.js';
const TOKEN = process.env.DSH_TOKEN, BASE = 'http://127.0.0.1:3080';
const browser = await pc.chromium.launch({ headless: true, channel: 'chrome', args: ['--no-sandbox'] });
const page = await (await browser.newContext({ ignoreHTTPSErrors: true })).newPage();
await page.goto(`${BASE}/?token=${TOKEN}`, { waitUntil: 'networkidle' }).catch(()=>{});
await page.waitForTimeout(2500);
await page.setViewportSize({ width: 353, height: 792 });
await page.waitForTimeout(800);
const info = await page.evaluate(() => {
  const walk = (el, d = 0) => {
    if (d > 6) return null;
    const r = el.getBoundingClientRect(), cs = getComputedStyle(el);
    if (r.width === 0 && r.height === 0) return null;
    return {
      t: el.tagName.toLowerCase(),
      c: (el.className || '').toString().slice(0, 60),
      r: [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)],
      pos: cs.position, disp: cs.display, of: cs.overflow,
      kids: [...el.children].slice(0, 12).map(k => walk(k, d + 1)).filter(Boolean),
    };
  };
  const vars = {};
  for (const sh of document.styleSheets) { try { for (const rule of sh.cssRules) { if (rule.style) for (const p of rule.style) if (p.startsWith('--')) vars[p] = rule.style.getPropertyValue(p); } } catch {} }
  return {
    html: walk(document.documentElement),
    vars: Object.fromEntries(Object.entries(vars).slice(0, 40)),
    bodyText: document.body.innerText.slice(0, 400),
    cssFiles: [...document.styleSheets].map(s => s.href).filter(Boolean).slice(0, 10),
  };
});
console.log(JSON.stringify(info, null, 1));
await browser.close();
