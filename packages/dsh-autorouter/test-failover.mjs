import { apply } from '/root/deepseek_harness/packages/dsh-autorouter/index.js'
import assert from 'node:assert/strict'

// 1) Name/badge: listModels returns "⍟AutoRouter"
let adapter
const registered = []
class FakeFailure extends Error { constructor(code, message='x') { super(message); this.code = code } }
const ctx = {
  llm: { registerAdapter: (ids, a) => { registered.push([ids, a]); adapter = a }, emitAdaptersUpdated: () => {} },
  logger: { info: () => {} },
}
// priceDefaults: тестируем failover, поэтому фиксируем дешёвую Polza (реальные цены — в test-router/test-prices).
const cheapPolza = { polzaFlash: { prompt: 2.46, cacheRead: 1.72, completion: 12.3 } }
const cfg = { log: '/tmp/ar-failover-test.log', stateFile: '/tmp/ar-failover-test.state.json', priceFile: '/nonexistent-prices.json', priceDefaults: cheapPolza, cooldownMs: 120000 }
apply(ctx, cfg)
const models = await adapter.listModels('autorouter')
assert.equal(models[0].name, '⍟AutoRouter')
console.log('1 ok: model name =', models[0].name, 'badge =', models[0].badge)

// 2) Failover: primary polza fails TRANSPORT -> fallback flash-official succeeds
const calls = []
const streamImpl = (opts) => (async function* () {
  calls.push(opts.provider + '/' + opts.model)
  if (opts.provider === 'polza') {
    yield { type: 'finish', reason: { kind: 'error', failure: { code: 'TRANSPORT', message: 'connection' } } }
    return
  }
  yield { type: 'content', text: 'hello from fallback' }
  yield { type: 'finish', reason: { kind: 'stop' } }
})()
ctx.llm.stream = (opts) => streamImpl(opts)
// simple task should choose flash-polza (uncached cheap)
const options = { sessionId: 'session-test-failover-1', messages: [{ role: 'system', content: 'sys'.repeat(100) }, { role: 'user', content: 'Как дела?' }], signal: undefined }
const chunks = []
for await (const c of adapter.stream(options)) chunks.push(c)
console.log('2 calls:', calls, 'chunks:', JSON.stringify(chunks))
assert.equal(calls[0], 'polza/deepseek/deepseek-v4.1-flash-1214')
assert.ok(calls[1], 'should call a fallback provider')
assert.notEqual(calls[1].split('/')[0], 'polza', 'fallback should be another provider')
assert.ok(chunks.some(c => c.text === 'hello from fallback'), 'fallback content delivered')
const badge = (await adapter.listModels('autorouter'))[0].badge
console.log('2 ok: failover delivered; badge =', JSON.stringify(badge))
assert.ok(badge && badge.text.includes('→'), 'badge shows failover chain')

// 3) Cooldown: within 120s next call should not pick polza at all
const calls2 = []
ctx.llm.stream = (opts) => { calls2.push(opts.provider + '/' + opts.model); return (async function* () { yield { type: 'content', text: 'ok' }; yield { type: 'finish', reason: { kind: 'stop' } } })() }
for await (const c of adapter.stream({ ...options, sessionId: 'session-test-failover-2' })) {}
assert.equal(calls2.length, 1)
assert.notEqual(calls2[0].split('/')[0], 'polza', 'cooldown should skip failing provider')
console.log('3 ok: cooldown skips polza ->', calls2[0])
// 4) Сбой после начала ответа: стрим не дублирует частичный текст, но провайдер уходит в cooldown,
//    и следующий запрос сразу идёт на резерв.
{
  let adapter2
  const calls = []
  const ctx2 = {
    llm: { registerAdapter: (_ids, a) => { adapter2 = a }, emitAdaptersUpdated: () => {} },
    logger: { info: () => {} },
  }
  apply(ctx2, { log: '/tmp/ar-late-fail.log', stateFile: '/tmp/ar-late-fail.state.json', priceFile: '/nonexistent-prices.json', priceDefaults: cheapPolza, cooldownMs: 120000 })
  ctx2.llm.stream = (opts) => {
    calls.push(opts.provider + '/' + opts.model)
    if (calls.length === 1) {
      return (async function* () {
        yield { type: 'content', text: 'partial answer' }
        yield { type: 'finish', reason: { kind: 'error', failure: { code: 'TRANSPORT', message: 'late transport' } } }
      })()
    }
    return (async function* () {
      yield { type: 'content', text: 'complete answer' }
      yield { type: 'finish', reason: { kind: 'stop' } }
    })()
  }
  const options = { sessionId: 'session-test-late-1', messages: [{ role: 'system', content: 'sys'.repeat(100) }, { role: 'user', content: 'Как дела?' }] }
  const first = []
  for await (const c of adapter2.stream(options)) first.push(c)
  assert.ok(first.some((c) => c.text === 'partial answer'), 'partial content delivered')
  assert.ok(first.some((c) => c.type === 'finish' && c.reason?.kind === 'error'), 'late failure propagated')
  assert.equal(calls.length, 1)
  assert.equal(calls[0].split('/')[0], 'polza')
  // новый запрос: polza в cooldown после late-сбоя -> official
  const second = []
  for await (const c of adapter2.stream({ ...options, sessionId: 'session-test-late-2' })) second.push(c)
  assert.equal(calls.length, 2)
  assert.notEqual(calls[1].split('/')[0], 'polza', 'late failure should cooldown provider for next request')
  assert.ok(second.some((c) => c.text === 'complete answer'))
  console.log('4 ok: post-content failure cooldown -> next request went to', calls[1])
}

// 5) INVALID_REQUEST от Polza (28.12.2026) — должен уйти на резерв, а не «запасного хода нет».
{
  let adapter3
  const calls = []
  const ctx3 = {
    llm: { registerAdapter: (_ids, a) => { adapter3 = a }, emitAdaptersUpdated: () => {} },
    logger: { info: () => {} },
  }
  apply(ctx3, { log: '/tmp/ar-invalid-request.log', stateFile: '/tmp/ar-invalid-request.state.json', priceFile: '/nonexistent-prices.json', priceDefaults: cheapPolza, cooldownMs: 120000 })
  ctx3.llm.stream = (opts) => {
    calls.push(opts.provider + '/' + opts.model)
    if (opts.provider === 'polza') {
      return (async function* () {
        yield { type: 'finish', reason: { kind: 'error', failure: { code: 'INVALID_REQUEST', message: 'Запрос отклонён. Проверьте параметры модели и попробуйте снова.' } } }
      })()
    }
    return (async function* () {
      yield { type: 'content', text: 'official fallback' }
      yield { type: 'finish', reason: { kind: 'stop' } }
    })()
  }
  const options3 = { sessionId: 'session-test-invalid-1', messages: [{ role: 'system', content: 'sys'.repeat(100) }, { role: 'user', content: 'Как дела?' }] }
  const got = []
  for await (const c of adapter3.stream(options3)) got.push(c)
  assert.equal(calls.length, 2, 'INVALID_REQUEST should try fallback')
  assert.equal(calls[0].split('/')[0], 'polza')
  assert.notEqual(calls[1].split('/')[0], 'polza', 'fallback should be another provider')
  assert.ok(got.some((c) => c.text === 'official fallback'), 'fallback content delivered')
  console.log('5 ok: INVALID_REQUEST fell back to', calls[1])
}

console.log('ALL FAILOVER TESTS PASSED')
