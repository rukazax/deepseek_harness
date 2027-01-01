import assert from 'node:assert/strict'
import { apply } from './index.js'

const stamp = process.pid
function makeCtx(streamImpl) {
  const state = { adapter: undefined, calls: [] }
  const ctx = {
    llm: {
      registerAdapter: (_ids, a) => { state.adapter = a },
      emitAdaptersUpdated: () => {},
      stream: (opts) => { state.calls.push(opts); return streamImpl(opts, state.calls.length) },
    },
    logger: { info: () => {} },
  }
  return { ctx, state }
}
// priceDefaults: для тестов reasoning фиксируем дешёвую Polza, чтобы маршрут был Polza;
// реальные цены и выбор cheapest проверяются в test-router/test-prices.
const cfg = (name) => ({ log: `/tmp/ar-reasoning-${stamp}.log`, stateFile: `/tmp/ar-reasoning-${stamp}-${name}.state.json`, priceFile: '/nonexistent-prices.json', priceDefaults: { polzaFlash: { prompt: 2.46, cacheRead: 1.72, completion: 12.3 } }, cooldownMs: 120000 })
const okStream = () => (async function* () {
  yield { type: 'content', text: 'ok' }
  yield { type: 'finish', reason: { kind: 'stop' } }
})()

// 1) Название и метаданные: ⍟AutoRouter, ручной выбор уровней, default low
{
  const { ctx, state } = makeCtx(okStream)
  apply(ctx, cfg('meta'))
  const models = await state.adapter.listModels('autorouter')
  assert.equal(models[0].name, '⍟AutoRouter')
  const resolved = await state.adapter.resolveModel('autorouter', 'auto')
  assert.equal(resolved.name, '⍟AutoRouter')
  assert.equal(resolved.reasoning.defaultEffort, 'low')
  assert.deepEqual(resolved.reasoning.efforts.map((e) => e.id), ['low', 'off', 'medium', 'high', 'max'])
  console.log('1 ok: label + reasoning metadata (manual efforts, default low)')
}

// 2) Polza-маршрут (simple): low как есть
{
  const { ctx, state } = makeCtx(okStream)
  apply(ctx, cfg('polza'))
  const options = { sessionId: 'session-reasoning-simple', messages: [{ role: 'system', content: 'sys'.repeat(100) }, { role: 'user', content: 'Как дела?' }] }
  for await (const _ of state.adapter.stream(options)) { /* consume */ }
  assert.equal(state.calls.length, 1)
  assert.equal(state.calls[0].provider, 'polza')
  assert.equal(state.calls[0].reasoningEffort, 'low')
  console.log('2 ok: Polza simple -> low')
}

// 3) Official hard (V4 Pro): low (official low — по указанию владельца)
{
  const { ctx, state } = makeCtx(okStream)
  apply(ctx, cfg('pro'))
  const options = { sessionId: 'session-reasoning-hard', messages: [{ role: 'system', content: 'sys'.repeat(100) }, { role: 'user', content: 'Докажи теорему и выведи формулу' }] }
  for await (const _ of state.adapter.stream(options)) { /* consume */ }
  assert.equal(state.calls.length, 1)
  assert.equal(state.calls[0].provider, 'deepseek-official')
  assert.equal(state.calls[0].model, 'deepseek-v4-pro')
  assert.equal(state.calls[0].reasoningEffort, 'low')
  console.log('3 ok: official hard V4 Pro -> low')
}

// 4) Failover: Polza (low) упал до контента -> official (low)
{
  const { ctx, state } = makeCtx((opts, idx) => {
    if (idx === 1) return (async function* () {
      yield { type: 'finish', reason: { kind: 'error', failure: { code: 'TRANSPORT', message: 'down' } } }
    })()
    return okStream()
  })
  apply(ctx, cfg('failover'))
  const options = { sessionId: 'session-reasoning-failover', messages: [{ role: 'system', content: 'sys'.repeat(100) }, { role: 'user', content: 'Как дела?' }] }
  const chunks = []
  for await (const c of state.adapter.stream(options)) chunks.push(c)
  assert.equal(state.calls.length, 2)
  assert.equal(state.calls[0].provider, 'polza')
  assert.equal(state.calls[0].reasoningEffort, 'low')
  assert.equal(state.calls[1].provider, 'deepseek-official')
  assert.equal(state.calls[1].reasoningEffort, 'low')
  assert.ok(chunks.some((c) => c.text === 'ok'))
  console.log('4 ok: failover Polza(low) -> official(low)')
}

// 5) Ручной выбор: Polza simple high → high
{
  const { ctx, state } = makeCtx(okStream)
  apply(ctx, cfg('manual-polza-high'))
  const options = { sessionId: 'session-reasoning-manual-1', reasoningEffort: 'high', messages: [{ role: 'system', content: 'sys'.repeat(100) }, { role: 'user', content: 'Как дела?' }] }
  for await (const _ of state.adapter.stream(options)) { /* consume */ }
  assert.equal(state.calls[0].provider, 'polza')
  assert.equal(state.calls[0].reasoningEffort, 'high')
  console.log('5 ok: manual Polza high -> high')
}

// 6) Ручной выбор: official hard medium → low (у official нет medium)
{
  const { ctx, state } = makeCtx(okStream)
  apply(ctx, cfg('manual-official-medium'))
  const options = { sessionId: 'session-reasoning-manual-2', reasoningEffort: 'medium', messages: [{ role: 'system', content: 'sys'.repeat(100) }, { role: 'user', content: 'Докажи теорему и выведи формулу' }] }
  for await (const _ of state.adapter.stream(options)) { /* consume */ }
  assert.equal(state.calls[0].provider, 'deepseek-official')
  assert.equal(state.calls[0].reasoningEffort, 'low')
  console.log('6 ok: manual official medium -> low')
}

// 7) Ручной выбор: Polza max → high (самый дешёвый подпровайдер не объявляет max)
{
  const { ctx, state } = makeCtx(okStream)
  apply(ctx, cfg('manual-polza-max'))
  const options = { sessionId: 'session-reasoning-manual-3', reasoningEffort: 'max', messages: [{ role: 'system', content: 'sys'.repeat(100) }, { role: 'user', content: 'Как дела?' }] }
  for await (const _ of state.adapter.stream(options)) { /* consume */ }
  assert.equal(state.calls[0].provider, 'polza')
  assert.equal(state.calls[0].reasoningEffort, 'high')
  console.log('7 ok: manual Polza max -> high')
}

// 8) Ручной выбор: official max → max
{
  const { ctx, state } = makeCtx(okStream)
  apply(ctx, cfg('manual-official-max'))
  const options = { sessionId: 'session-reasoning-manual-4', reasoningEffort: 'max', messages: [{ role: 'system', content: 'sys'.repeat(100) }, { role: 'user', content: 'Докажи теорему и выведи формулу' }] }
  for await (const _ of state.adapter.stream(options)) { /* consume */ }
  assert.equal(state.calls[0].provider, 'deepseek-official')
  assert.equal(state.calls[0].reasoningEffort, 'max')
  console.log('8 ok: manual official max -> max')
}

// 9) Ручной выбор off: Polza off → off
{
  const { ctx, state } = makeCtx(okStream)
  apply(ctx, cfg('manual-polza-off'))
  const options = { sessionId: 'session-reasoning-manual-5', reasoningEffort: 'off', messages: [{ role: 'system', content: 'sys'.repeat(100) }, { role: 'user', content: 'Как дела?' }] }
  for await (const _ of state.adapter.stream(options)) { /* consume */ }
  assert.equal(state.calls[0].provider, 'polza')
  assert.equal(state.calls[0].reasoningEffort, 'off')
  console.log('9 ok: manual Polza off -> off')
}

console.log('AUTOROUTER REASONING TESTS PASSED')
