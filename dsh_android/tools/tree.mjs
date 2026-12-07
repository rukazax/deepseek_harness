import pc from '/usr/lib/node_modules/@playwright/mcp/node_modules/playwright-core/index.js';
const TOKEN = process.env.DSH_TOKEN, BASE = 'http://127.0.0.1:3080';
const b = await pc.chromium.launch({ headless: true, channel: 'chrome', args: ['--no-sandbox'] });
const page = await (await b.newContext({ ignoreHTTPSErrors: true })).newPage();
await page.goto(`${BASE}/?token=${TOKEN}`, { waitUntil: 'networkidle' }).catch(()=>{});
await page.waitForTimeout(2500);
const line = (el, d) => {
  const r = el.getBoundingClientRect(), cs = getComputedStyle(el);
  const pad = '  '.repeat(d);
  let s = `${pad}${el.tagName.toLowerCase()}${el.id ? '#'+el.id : ''}.${(el.className||'').toString().slice(0,45)} [${Math.round(r.x)},${Math.round(r.y)} ${Math.round(r.width)}x${Math.round(r.height)}] ${cs.display}${cs.position!=='static'?'/'+cs.position:''}`;
  const kids = [...el.children].filter(k => k.getBoundingClientRect().width > 0);
  s += kids.length ? ` (${kids.length})` : '';
  let out = [s];
  if (d < 5) for (const k of kids.slice(0, 7)) out = out.concat(line(k, d + 1));
  return out;
};
for (const w of [353, 718]) {
  await page.setViewportSize({ width: w, height: w === 353 ? 792 : 781 });
  await page.waitForTimeout(800);
  const dump = await page.evaluate((src) => {
    const line = eval('(' + src + ')');
    return line(document.body, 0).slice(0, 60).join('\n');
  }, line.toString());
  console.log(`\n===== width ${w} =====`);
  console.log(dump);
}
await b.close();
