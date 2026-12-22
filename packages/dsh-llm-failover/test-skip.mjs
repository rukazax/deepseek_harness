import assert from 'node:assert/strict'
import { apply } from './impl.js'

async function mount() {
  let handler
  const ctx = {
    logger: { warn: () => {} },
    on(event, fn) { if (event === 'agent/request-error') handler = fn },
  }
  await apply(ctx, { chain: [{ provider: 'deepseek-official', model: 'deepseek-flash' }, { provider: 'polza', model: 'deepseek/deepseek-v4.1-flash-1214' }], codes: ['TRANSPORT'] })
  assert.equal(typeof handler, 'function')
  return handler
}

function makeAgent(currentProvider) {
  const selected = []
  let followups = 0
  const agent = {
    id: 'a-' + currentProvider,
    session: { id: 's-' + currentProvider + '-' + Math.random() },
    model: {
      current: () => ({ provider: currentProvider, model: currentProvider === 'autorouter' ? 'auto' : 'x' }),
      select: (sel) => selected.push(sel),
    },
    followup: () => { followups++ },
  }
  return { agent, selected, followups: () => followups }
}

// 1) Агент на AutoRouter, но событие пришло с внутреннего deepseek-official: внешний failover не вмешивается
{
  const handler = await mount()
  const { agent, selected, followups } = makeAgent('autorouter')
  let nextCalls = 0
  await handler({ agent, provider: 'deepseek-official', failure: { code: 'TRANSPORT', message: 'transport failed' } }, () => { nextCalls++ })
  assert.equal(nextCalls, 1, 'next() called')
  assert.equal(selected.length, 0, 'no model switch away from autorouter')
  assert.equal(followups(), 0, 'no rescue followup')
  console.log('1 ok: autorouter active + inner provider failure -> skipped')
}

// 2) Обычный провайдер polza: переключает на deepseek-official и ставит rescue
{
  const handler = await mount()
  const { agent, selected, followups } = makeAgent('polza')
  let nextCalls = 0
  await handler({ agent, provider: 'polza', failure: { code: 'TRANSPORT', message: 'transport failed' } }, () => { nextCalls++ })
  assert.equal(nextCalls, 0)
  assert.equal(selected.length, 1)
  assert.equal(selected[0].provider, 'deepseek-official')
  assert.equal(followups(), 1)
  console.log('2 ok: polza failure -> deepseek-official')
}

// 3) Агент на deepseek-official: переключает на polza
{
  const handler = await mount()
  const { agent, selected, followups } = makeAgent('deepseek-official')
  await handler({ agent, provider: 'deepseek-official', failure: { code: 'TRANSPORT', message: 'transport failed' } }, () => {})
  assert.equal(selected.length, 1)
  assert.equal(selected[0].provider, 'polza')
  assert.equal(followups(), 1)
  console.log('3 ok: deepseek-official failure -> polza')
}

console.log('LLM-FAILOVER SKIP TESTS PASSED')
