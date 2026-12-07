import pc from '/usr/lib/node_modules/@playwright/mcp/node_modules/playwright-core/index.js';
const TOKEN = process.env.DSH_TOKEN;
const BASE = 'http://127.0.0.1:3080';
const device = { name: 'Honor Magic V3', screen: { outer: { w: 1060, h: 2376, dpr: 3 }, inner: { w: 2156, h: 2344, dpr: 3 } } };
const sizes = [
  ['outer-portrait', 353, 792, 3],
  ['inner-portrait', 718, 781, 3],
  ['inner-landscape', 781, 718, 3],
];
const browser = await pc.chromium.launch({ headless: true, channel: 'chrome', args: ['--no-sandbox'] });
const ctx = await browser.newContext({ ignoreHTTPSErrors: true });
const page = await ctx.newPage();
await page.goto(`${BASE}/?token=${TOKEN}`, { waitUntil: 'domcontentloaded' });
await page.waitForTimeout(1500);
const out = {};
for (const [name, w, h, dpr] of sizes) {
  await page.setViewportSize({ width: w, height: h });
  await page.waitForTimeout(1200);
  const m = await page.evaluate(() => {
    const de = document.documentElement;
    const nodes = [...document.querySelectorAll('body *')].slice(0, 4000);
    const vis = nodes.filter(n => { const r = n.getBoundingClientRect(); return r.width > 0 && r.height > 0; });
    let widest = null, maxW = 0;
    for (const n of vis) { const r = n.getBoundingClientRect(); if (r.width > maxW) { maxW = r.width; widest = n; } }
    const tiny = vis.filter(n => { const r = n.getBoundingClientRect(); const fs = parseFloat(getComputedStyle(n).fontSize); return r.height < 30 && n.innerText && n.innerText.trim().length > 0 && fs < 12; }).length;
    const smallTargets = vis.filter(n => { const r = n.getBoundingClientRect(); return (n.tagName === 'BUTTON' || n.getAttribute('role') === 'button') && (r.height < 40 || r.width < 40); }).length;
    const buttons = vis.filter(n => n.tagName === 'BUTTON' || n.getAttribute('role') === 'button').length;
    return {
      innerW: innerWidth, innerH: innerHeight, dpr: devicePixelRatio,
      scrollW: de.scrollWidth, scrollH: de.scrollHeight,
      hOverflow: de.scrollWidth - innerWidth,
      widest: widest ? { tag: widest.tagName, cls: (widest.className || '').toString().slice(0, 80), w: Math.round(maxW) } : null,
      bodyBg: getComputedStyle(document.body).backgroundColor,
      buttons, smallTargets, tinyTextNodes: tiny,
      fonts: getComputedStyle(document.body).fontFamily.slice(0, 60),
      title: document.title,
      textLen: document.body.innerText.length,
    };
  });
  out[name] = m;
  await page.screenshot({ path: `/root/deepseek_harness/dsh_android/shots/raw-${name}.png` });
}
console.log(JSON.stringify(out, null, 2));
await browser.close();
