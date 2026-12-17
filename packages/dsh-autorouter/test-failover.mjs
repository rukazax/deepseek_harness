import { readFileSync, writeFileSync, chmodSync } from 'node:fs'
import { apply, chainFor, DEFAULT_CHAIN } from '/root/pkgs/dsh-autorouter/index.js'
// Боевой mode.json не трогаем: тест работает со своим временным файлом.
process.env.DSH_AUTOROUTER_MODE_FILE = '/tmp/dsh-autorouter-test-mode.json'
const MODE = process.env.DSH_AUTOROUTER_MODE_FILE
const GOOD = '{"mode":"web","reason":"ручная проверка прошла (3807 мс)","at":"2026-12-16T05:23:32Z"}'
writeFileSync(MODE, GOOD)
const chain = [
  { provider: 'deepseek-web', model: 'deepseek-chat', effort: 'high' },
  { provider: 'deepseek-web', model: 'deepseek-chat', effort: 'max' },
  { provider: 'deepseek-web', model: 'deepseek-reasoner', effort: 'high' },
  { provider: 'deepseek-web', model: 'deepseek-reasoner', effort: 'max' },
  { provider: 'zai', model: 'glm-5.3-flash', effort: 'low' },
  { provider: 'zai', model: 'glm-5.3-flash', effort: 'high' },
  { provider: 'zai', model: 'glm-5.3-flash', effort: 'max' },
  { provider: 'deepseek-official', model: 'deepseek-flash', effort: 'low' },
  { provider: 'deepseek-official', model: 'deepseek-flash', effort: 'high' },
  { provider: 'deepseek-official', model: 'deepseek-flash', effort: 'max' },
]
let plan = {}, calls = [], attempts = {}
function mk() {
  return {
    logger: { info() {} },
    llm: {
      registerAdapter(p, a) { this.adapter = a },
      async *stream(o) {
        const k = `${o.provider}/${o.model}/${o.reasoningEffort}`
        const kk = `${o.provider}/${o.model}`
        calls.push(k)
        const raw = plan[k] ?? plan[kk]
        const b = Array.isArray(raw) ? raw[Math.min(attempts[k] ?? 0, raw.length - 1)] : raw
        attempts[k] = (attempts[k] ?? 0) + 1
        if (b === 'throw') throw Object.assign(new Error('boom'), { code: 'HTTP_429' })
        if (b && b !== 'ok') {
          yield { type: 'start' }
          yield { type: 'finish', reason: { kind: 'error', failure: { code: b } } }
          return
        }
        yield { type: 'start' }
        yield { type: 'text', text: `ok ${o.model}` }
        yield { type: 'finish', reason: { kind: 'stop' } }
      },
    },
  }
}
async function go(cfg, msg, purpose, opts = {}, p = {}) {
  plan = p; calls = []; attempts = {}
  const ctx = mk(); apply(ctx, cfg)
  let out = '', fin = ''
  try {
    for await (const c of ctx.llm.adapter.stream({ messages: [{ role: 'user', content: msg }], purpose, ...opts })) {
      if (c.type === 'text') out += c.text
      if (c.type === 'finish') fin = JSON.stringify(c.reason)
    }
  } catch (e) { fin = 'THROW ' + (e.code || e.message) }
  return { ctx, calls, out, fin }
}
let bad = 0
const t = (name, ok, info) => { if (!ok) bad++; console.log(ok ? 'PASS' : 'FAIL', name, '|', info) }
const cfg = { log: '/tmp/ar-test.log', chain, accountFailover: { enabled: false } }
const X9 = 'x'.repeat(9000), X40 = 'x'.repeat(41000)
let r = await go(cfg, 'hi')
t('simple -> deepseek-chat high', JSON.stringify(r.calls) === '["deepseek-web/deepseek-chat/high"]', r.calls.join(' > '))
r = await go(cfg, 'почему не работает этот код')
t('complex marker -> deepseek-reasoner high', JSON.stringify(r.calls) === '["deepseek-web/deepseek-reasoner/high"]', r.calls.join(' > '))
r = await go(cfg, X9)
t('>=6000 -> deepseek-reasoner high', JSON.stringify(r.calls) === '["deepseek-web/deepseek-reasoner/high"]', r.calls.join(' > '))
r = await go(cfg, X40)
t('>40000 -> deepseek-reasoner max', JSON.stringify(r.calls) === '["deepseek-web/deepseek-reasoner/max"]', r.calls.join(' > '))
r = await go(cfg, 'сделай параллельно по всем файлам')
t('parallel -> deepseek-reasoner max', JSON.stringify(r.calls) === '["deepseek-web/deepseek-reasoner/max"]', r.calls.join(' > '))
writeFileSync(MODE, GOOD)
r = await go(cfg, 'hi', undefined, {}, { 'deepseek-web/deepseek-chat/high': 'AUTH' })
t('chat high AUTH -> skip remaining web, go to zai low', r.calls.join('>') === 'deepseek-web/deepseek-chat/high>zai/glm-5.3-flash/low' && r.out.includes('glm-5.3-flash'), r.calls.join(' > '))
writeFileSync(MODE, GOOD)
r = await go(cfg, 'hi', undefined, {}, {
  'deepseek-web/deepseek-chat': 'AUTH', 'deepseek-web/deepseek-reasoner': 'AUTH',
  'zai/glm-5.3-flash': 'QUOTA', 'deepseek-official/deepseek-flash': 'HTTP_401',
})
t('web AUTH -> remaining chain without web entries (7) then error', r.calls.length === 7 && r.calls[1] === 'zai/glm-5.3-flash/low' && r.fin.includes('HTTP_401'), `${r.calls.length}: ` + r.calls.join(' > ') + ' fin=' + r.fin.slice(0, 60))
writeFileSync(MODE, GOOD)
r = await go(cfg, 'hi', 'title')
t('aux purpose -> deepseek-chat high', JSON.stringify(r.calls) === '["deepseek-web/deepseek-chat/high"]', r.calls.join(' > '))
writeFileSync(MODE, '{"mode":"api","reason":"test"}')
r = await go(cfg, 'hi')
t('mode=api simple -> glm-5.3-flash low (web skipped)', r.calls.join('>') === 'zai/glm-5.3-flash/low', r.calls.join(' > '))
r = await go(cfg, 'почему не работает')
t('mode=api complex -> glm-5.3-flash high', r.calls.join('>') === 'zai/glm-5.3-flash/high', r.calls.join(' > '))
r = await go(cfg, X40)
t('mode=api large -> glm-5.3-flash max', r.calls.join('>') === 'zai/glm-5.3-flash/max', r.calls.join(' > '))
writeFileSync(MODE, '{"mode":"api","reason":"test"}')
r = await go(cfg, 'hi', undefined, {}, { 'zai/glm-5.3-flash': 'ABORTED' })
t('non-switchable ABORTED -> no fallback, error surfaced', r.calls.length === 1 && r.fin.includes('ABORTED') && JSON.parse(readFileSync(MODE, 'utf8')).mode === 'api', r.calls.join(' > ') + ' fin=' + r.fin.slice(0, 50))
writeFileSync(MODE, GOOD)
r = await go(cfg, 'hi', undefined, {}, { 'deepseek-web/deepseek-chat': 'ABORTED' })
t('web non-switchable ABORTED -> no fallback, mode untouched', r.calls.length === 1 && r.fin.includes('ABORTED') && readFileSync(MODE, 'utf8') === GOOD, r.calls.join(' > ') + ' fin=' + r.fin.slice(0, 50))
writeFileSync(MODE, GOOD)
r = await go(cfg, 'hi', undefined, {}, { 'deepseek-web/deepseek-chat': 'HTTP_500' })
t('web HTTP_500 -> failover within web then reasoner, mode untouched', r.calls.join('>') === 'deepseek-web/deepseek-chat/high>deepseek-web/deepseek-chat/max>deepseek-web/deepseek-reasoner/high' && r.out.includes('deepseek-reasoner'), r.calls.join(' > '))
writeFileSync(MODE, GOOD)
r = await go(cfg, 'hi', undefined, {}, { 'deepseek-web/deepseek-chat': 'CONTEXT_WINDOW_EXCEEDED' })
t('context overflow skips same model, stays on web, mode=web', r.calls.join('>') === 'deepseek-web/deepseek-chat/high>deepseek-web/deepseek-reasoner/high' && r.out.includes('deepseek-reasoner') && readFileSync(MODE, 'utf8') === GOOD, r.calls.join(' > '))
// --- 17.12.2026: PROVIDER_ERROR (40303 CHALLENGE_REQUIRED / RISK_DEVICE) и смена аккаунта ---
writeFileSync(MODE, GOOD)
r = await go(cfg, 'hi', undefined, {}, { 'deepseek-web/deepseek-chat/high': 'PROVIDER_ERROR' })
t('web PROVIDER_ERROR (failover disabled) -> skip web, continue on zai, mode=api',
  r.calls.join('>') === 'deepseek-web/deepseek-chat/high>zai/glm-5.3-flash/low' && r.out.includes('glm-5.3-flash') && JSON.parse(readFileSync(MODE, 'utf8')).mode === 'api',
  r.calls.join(' > ') + ' mode=' + JSON.parse(readFileSync(MODE, 'utf8')).mode + ' fin=' + r.fin.slice(0, 60))

writeFileSync('/tmp/ar-mock-failover-ok', '#!/bin/sh\necho \'{"ok":true,"from_id":"acc_14b97ff0","next_id":"acc_23222b58","already_switched":false,"probed":[]}\'\n')
writeFileSync('/tmp/ar-mock-failover-none', '#!/bin/sh\necho \'{"ok":false,"from_id":"acc_14b97ff0","error":"no_working_account","probed":[]}\'\n')
chmodSync('/tmp/ar-mock-failover-ok', 0o755); chmodSync('/tmp/ar-mock-failover-none', 0o755)
const cfgAF = { ...cfg, accountFailover: { enabled: true, command: '/tmp/ar-mock-failover-ok', retryDelayMs: 5, maxSwitches: 2 } }
writeFileSync(MODE, GOOD)
r = await go(cfgAF, 'hi', undefined, {}, { 'deepseek-web/deepseek-chat/high': ['PROVIDER_ERROR', 'ok'] })
t('web PROVIDER_ERROR + account failover OK -> same model retried on next account, mode stays web',
  r.calls.join('>') === 'deepseek-web/deepseek-chat/high>deepseek-web/deepseek-chat/high' && r.out.includes('ok deepseek-chat') && JSON.parse(readFileSync(MODE, 'utf8')).mode === 'web',
  r.calls.join(' > ') + ' out=' + r.out + ' mode=' + JSON.parse(readFileSync(MODE, 'utf8')).mode)

writeFileSync(MODE, GOOD)
r = await go(cfgAF, 'hi', undefined, {}, { 'deepseek-web/deepseek-chat/high': ['AUTH', 'ok'] })
t('web AUTH + account failover OK -> retry same model on next account, mode stays web',
  r.calls.join('>') === 'deepseek-web/deepseek-chat/high>deepseek-web/deepseek-chat/high' && r.out.includes('ok deepseek-chat') && JSON.parse(readFileSync(MODE, 'utf8')).mode === 'web',
  r.calls.join(' > ') + ' mode=' + JSON.parse(readFileSync(MODE, 'utf8')).mode)

const cfgAFnone = { ...cfg, accountFailover: { enabled: true, command: '/tmp/ar-mock-failover-none', retryDelayMs: 5, maxSwitches: 2 } }
writeFileSync(MODE, GOOD)
r = await go(cfgAFnone, 'hi', undefined, {}, { 'deepseek-web/deepseek-chat/high': 'PROVIDER_ERROR' })
t('web PROVIDER_ERROR + no account -> mode=api, continue on zai without interruption',
  r.calls.join('>') === 'deepseek-web/deepseek-chat/high>zai/glm-5.3-flash/low' && r.out.includes('glm-5.3-flash') && JSON.parse(readFileSync(MODE, 'utf8')).mode === 'api',
  r.calls.join(' > ') + ' mode=' + JSON.parse(readFileSync(MODE, 'utf8')).mode + ' fin=' + r.fin.slice(0, 60))

writeFileSync(MODE, GOOD)
r = await go(cfgAFnone, 'hi', undefined, {}, { 'deepseek-web/deepseek-chat/high': 'SERVER' })
t('web SERVER + no account -> mode=api, continue on zai without interruption',
  r.calls.join('>') === 'deepseek-web/deepseek-chat/high>zai/glm-5.3-flash/low' && r.out.includes('glm-5.3-flash') && JSON.parse(readFileSync(MODE, 'utf8')).mode === 'api',
  r.calls.join(' > ') + ' mode=' + JSON.parse(readFileSync(MODE, 'utf8')).mode + ' fin=' + r.fin.slice(0, 60))

const cf = (c, tier, forced) => chainFor(c, tier, forced).map((x) => `${x.provider}/${x.model}@${x.effort}`).join(' -> ')
t('chainFor simple', cf(cfg, 'simple', false) === chain.map((x) => `${x.provider}/${x.model}@${x.effort}`).join(' -> '), cf(cfg, 'simple', false).slice(0, 60))
t('chainFor complex', cf(cfg, 'complex', false).startsWith('deepseek-web/deepseek-reasoner@high -> deepseek-web/deepseek-reasoner@max'), cf(cfg, 'complex', false).slice(0, 80))
t('chainFor large', cf(cfg, 'large', false).startsWith('deepseek-web/deepseek-reasoner@max -> zai/glm-5.3-flash@low'), cf(cfg, 'large', false).slice(0, 80))
t('chainFor forced simple', cf(cfg, 'simple', true).startsWith('zai/glm-5.3-flash@low'), cf(cfg, 'simple', true).slice(0, 80))
t('chainFor forced complex', cf(cfg, 'complex', true).startsWith('zai/glm-5.3-flash@high'), cf(cfg, 'complex', true).slice(0, 80))
t('chainFor forced large', cf(cfg, 'large', true).startsWith('zai/glm-5.3-flash@max'), cf(cfg, 'large', true).slice(0, 80))
t('DEFAULT_CHAIN length 10', DEFAULT_CHAIN.length === 10, String(DEFAULT_CHAIN.length))
writeFileSync(MODE, GOOD)
writeFileSync(MODE, GOOD)
console.log('mode file final:', readFileSync(MODE, 'utf8'))
process.exit(bad)
