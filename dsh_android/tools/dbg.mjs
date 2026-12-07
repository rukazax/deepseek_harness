import pc from '/usr/lib/node_modules/@playwright/mcp/node_modules/playwright-core/index.js';
const TOKEN = process.env.DSH_TOKEN, BASE = 'http://127.0.0.1:3080';
const b = await pc.chromium.launch({ headless: true, channel: 'chrome', args: ['--no-sandbox'] });
const page = await (await b.newContext({ ignoreHTTPSErrors: true })).newPage();
await page.goto(`${BASE}/?token=${TOKEN}`, { waitUntil: 'networkidle' }).catch(()=>{});
await page.waitForTimeout(3000);
const r = await page.evaluate(() => {
  const root = document.getElementById('root');
  const all = [...document.querySelectorAll('*')];
  return {
    total: all.length,
    rootKids: root ? root.children.length : -1,
    rootHTML: root ? root.innerHTML.slice(0, 300) : '',
    bodyKids: [...document.body.children].map(e => e.tagName + ':' + e.children.length),
    frames: [...document.querySelectorAll('iframe')].map(f => f.src),
    sample: all.slice(0, 25).map(e => { const b = e.getBoundingClientRect(); return `${e.tagName}.${(e.className||'').toString().slice(0,30)} ${Math.round(b.width)}x${Math.round(b.height)}`; }),
  };
});
console.log(JSON.stringify(r, null, 1));
await b.close();
