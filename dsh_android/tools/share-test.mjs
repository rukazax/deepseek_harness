import pc from '/usr/lib/node_modules/@playwright/mcp/node_modules/playwright-core/index.js';
import fs from 'node:fs';
const TOKEN = process.env.DSH_TOKEN, BASE = 'http://127.0.0.1:3080';
const b64 = Buffer.from('проверка вложения из share\n').toString('base64');
const b = await pc.chromium.launch({ headless: true, channel: 'chrome', args: ['--no-sandbox'] });
const p = await (await b.newContext({ viewport: { width: 900, height: 900 }, ignoreHTTPSErrors: true })).newPage();
await p.addInitScript((data) => {
  window.DshAndroid = { readSharedFile: () => data, getSharedFiles: () => '[]' };
}, b64);
await p.goto(`${BASE}/?token=${TOKEN}`, { waitUntil: 'networkidle' }).catch(()=>{});
await p.waitForTimeout(3000);
const list = JSON.stringify([{ name: 'share-test.txt', type: 'text/plain' }]);
const script = "(async()=>{const list=" + list + ";"
  + "const waitFor=(sel)=>new Promise(res=>{let n=0;const t=setInterval(()=>{"
  + "const el=document.querySelector(sel);if(el||++n>40){clearInterval(t);res(el);}},200);});"
  + "const input=await waitFor('input[type=file]');if(!input)return 'no-input';"
  + "const dt=new DataTransfer();"
  + "for(let i=0;i<list.length;i++){const b64=window.DshAndroid.readSharedFile(i);"
  + "const bin=atob(b64);const bytes=new Uint8Array(bin.length);"
  + "for(let k=0;k<bin.length;k++)bytes[k]=bin.charCodeAt(k);"
  + "dt.items.add(new File([bytes],list[i].name,{type:list[i].type}));}"
  + "input.files=dt.files;input.dispatchEvent(new Event('change',{bubbles:true}));"
  + "return 'ok:'+dt.files.length;})()";
const res = await p.evaluate(script);
await p.waitForTimeout(1200);
const chips = await p.evaluate(() => (document.body.innerText.match(/share-test\.txt/g) || []).length);
console.log('RESULT', res, 'chips', chips);
// список чатов тем же кодом, что в приложении
const sess = await p.evaluate(async () => {
  const r = await fetch(new URL('api/session/list', location.href), { method: 'POST', headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ type: 'client-request', rpcId: 'share-' + Date.now(), method: 'session/list', payload: { args: { _request: {} } } }) });
  const j = await r.json();
  const it = (j.result && j.result.value && j.result.value.items) || [];
  return it.map(i => ({ id: i.sessionId, title: (i.projections && i.projections.values && i.projections.values.title) || i.sessionId })).slice(0, 5);
});
console.log('SESSIONS', JSON.stringify(sess).slice(0, 400));
await b.close();
