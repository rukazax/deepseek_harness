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

// 1) Название и метаданные: AutoRouter⍟, reasoning = low по умолчанию
{
  const { ctx, state } = makeCtx(okStream)
  apply(ctx, cfg('meta'))
  const models = await state.adapter.listModels('autorouter')
  assert.equal(models[0].name, 'AutoRouter⍟')
  const resolved = await state.adapter.resolveModel('autorouter', 'auto')
  assert.equal(resolved.name, 'AutoRouter⍟')
  assert.equal(resolved.reasoning.defaultEffort, 'low')
  assert.deepEqual(resolved.reasoning.efforts.map((e) => e.id), ['low'])
  console.log('1 ok: label + reasoning metadata (default low)')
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

console.log('AUTOROUTER REASONING TESTS PASSED')
