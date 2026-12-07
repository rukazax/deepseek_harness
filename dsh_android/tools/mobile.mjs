import pc from '/usr/lib/node_modules/@playwright/mcp/node_modules/playwright-core/index.js';
const TOKEN = process.env.DSH_TOKEN, BASE = 'http://127.0.0.1:3080';
const cases = [
  ['outer-353', 353, 792, 3],
  ['inner-718', 718, 781, 3],
  ['inner-781-land', 781, 718, 3],
];
const b = await pc.chromium.launch({ headless: true, channel: 'chrome', args: ['--no-sandbox'] });
for (const [name, width, height, dpr] of cases) {
  const ctx = await b.newContext({ viewport: { width, height }, deviceScaleFactor: dpr, isMobile: true, hasTouch: true, ignoreHTTPSErrors: true });
  const page = await ctx.newPage();
  await page.goto(`${BASE}/?token=${TOKEN}`, { waitUntil: 'networkidle' }).catch(()=>{});
  await page.waitForTimeout(3000);
  const r = await page.evaluate(() => {
    const frame = document.querySelector('[data-rightbar-collapsed]');
    const col = (sel) => { const e = document.querySelector(sel); if (!e) return null; const b = e.getBoundingClientRect(); return [Math.round(b.x), Math.round(b.y), Math.round(b.width), Math.round(b.height)]; };
    const btns = [...document.querySelectorAll('button,[role=button]')].filter(e => e.getBoundingClientRect().width > 0).map(e => { const b = e.getBoundingClientRect(); return `${Math.round(b.width)}x${Math.round(b.height)} "${(e.getAttribute('aria-label')||e.getAttribute('title')||e.innerText||'').trim().slice(0,28)}"`; });
    return {
      vw: innerWidth, vh: innerHeight, dpr: devicePixelRatio,
      cols: frame ? getComputedStyle(frame).gridTemplateColumns : null,
      mask: col('.pI_x6G_drawerMask'), sidebar: col('.pI_x6G_sidebarCol'), center: col('.pI_x6G_centerCol'),
      composerH: (() => { const e = document.querySelector('[data-slot="conversation.composer"]'); if(!e) return null; const b = e.getBoundingClientRect(); return [Math.round(b.width), Math.round(b.height), Math.round(b.y)]; })(),
      btns: btns.slice(0, 22),
      scrollH: document.documentElement.scrollHeight,
    };
  });
  console.log(name, JSON.stringify(r, null, 1));
  await page.screenshot({ path: `shots/mob-${name}.png` });
  await ctx.close();
}
await b.close();
