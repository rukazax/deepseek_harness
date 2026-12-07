import pc from '/usr/lib/node_modules/@playwright/mcp/node_modules/playwright-core/index.js';
const TOKEN = process.env.DSH_TOKEN, BASE = 'http://127.0.0.1:3080';
const cases = [['outer-353',353,792,3],['inner-718',718,781,3],['inner-781',781,718,3]];
const b = await pc.chromium.launch({ headless: true, channel: 'chrome', args: ['--no-sandbox'] });
for (const [name,w,h,dpr] of cases) {
  const ctx = await b.newContext({ viewport:{width:w,height:h}, deviceScaleFactor: dpr, isMobile:true, hasTouch:true, ignoreHTTPSErrors:true });
  const page = await ctx.newPage();
  await page.goto(`${BASE}/?token=${TOKEN}`, { waitUntil:'networkidle' }).catch(()=>{});
  await page.waitForTimeout(2800);
  const r = await page.evaluate(() => {
    const q = s => { const e = document.querySelector(`[data-slot="${s}"]`); if(!e) return null; const b=e.getBoundingClientRect(); const cs=getComputedStyle(e); return {x:Math.round(b.x),y:Math.round(b.y),w:Math.round(b.width),h:Math.round(b.height),maxW:cs.maxWidth,pad:cs.padding}; };
    const frame = document.querySelector('[data-rightbar-collapsed]');
    return {
      cols: frame ? getComputedStyle(frame).gridTemplateColumns : null,
      main: q('main'), conv: q('main.conversation'), composer: q('conversation.composer'),
      hero: q('conversation.hero.frame'), session: q('conversation.session'),
      header: q('conversation.header'), sidebar: q('sidebar'),
      bodyScroll: document.documentElement.scrollHeight,
      vh: innerHeight,
    };
  });
  console.log(name, JSON.stringify(r));
  await ctx.close();
}
await b.close();
