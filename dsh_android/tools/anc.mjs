import pc from '/usr/lib/node_modules/@playwright/mcp/node_modules/playwright-core/index.js';
const TOKEN = process.env.DSH_TOKEN, BASE = 'http://127.0.0.1:3080';
const b = await pc.chromium.launch({ headless: true, channel: 'chrome', args: ['--no-sandbox'] });
const ctx = await b.newContext({ viewport:{width:718,height:781}, deviceScaleFactor:3, isMobile:true, hasTouch:true, ignoreHTTPSErrors:true });
const page = await ctx.newPage();
await page.goto(`${BASE}/?token=${TOKEN}`, { waitUntil:'networkidle' }).catch(()=>{});
await page.waitForTimeout(2800);
const r = await page.evaluate(() => {
  const ta = document.querySelector('textarea');
  const chain = [];
  let n = ta;
  while (n && n !== document.body) {
    const b = n.getBoundingClientRect(), cs = getComputedStyle(n);
    chain.push({tag:n.tagName.toLowerCase(), cls:(n.className||'').toString().slice(0,40), slot:n.getAttribute('data-slot'), w:Math.round(b.width), h:Math.round(b.height), x:Math.round(b.x), maxW:cs.maxWidth, pad:cs.padding, disp:cs.display});
    n = n.parentElement;
  }
  const msgs = [...document.querySelectorAll('[data-slot*="message"], .ds-markdown, [class*="markdown"]')].slice(0,5).map(e=>{const b=e.getBoundingClientRect();return [e.className.toString().slice(0,30), Math.round(b.width)];});
  return {chain, msgs, selection: window.getSelection().toString().slice(0,10)};
});
console.log(JSON.stringify(r, null, 1));
await b.close();
