import assert from 'node:assert/strict'
import { providerOffers, selectPolzaOffer, buildPriceMeta, mergePriceData, providerLevels } from './scripts/sync-polza-price.mjs'

// Реальные данные Polza на 23.12.2026 (снимок /api/v1/models/deepseek/deepseek-v4.1-flash-1214)
const modelInfo = {
  id: 'deepseek/deepseek-v4.1-flash-1214',
  top_provider: { name: 'scx-ai-gp' },
  providers: [
    { name: 'deepseek', pricing: { prompt_per_million: '18.30168000', completion_per_million: '73.20672000', input_cache_read_per_million: '0.36603360' }, reasoning: { supported_efforts: ['low', 'medium', 'high'] }, capabilities: { reasoning_toggle: { status: 'ignored' } } },
    { name: 'inference-net', pricing: { prompt_per_million: '10.73698560', completion_per_million: '85.16381760', input_cache_read_per_million: '0.85407840' }, capabilities: { reasoning_effort: { status: 'supported', values: ['none', 'low', 'high', 'xhigh', 'max'] }, reasoning_toggle: { status: 'ignored' } } },
    { name: 'reka', pricing: { prompt_per_million: '18.30168000', completion_per_million: '73.20672000', input_cache_read_per_million: '0.36603360' }, reasoning: { supported_efforts: ['none', 'minimal', 'low', 'medium', 'high', 'xhigh', 'max'] }, capabilities: { reasoning_toggle: { status: 'supported' } } },
    { name: 'scx-ai-gp', pricing: { prompt_per_million: '12.20112000', completion_per_million: '48.80448000', input_cache_read_per_million: '0.30502800' }, capabilities: { reasoning_effort: { status: 'supported', values: ['none', 'low', 'medium', 'high'] }, reasoning_toggle: { status: 'ignored' } } },
    { name: 'runware', pricing: { prompt_per_million: '18.30168000', completion_per_million: '73.20672000', input_cache_read_per_million: '0.36603360' }, reasoning: { supported_efforts: [] }, capabilities: { reasoning_toggle: { status: 'ignored' } } },
  ],
}

// 1. none → off, если reasoning.mandatory !== true (как в polza-плагине):
//    scx-ai-gp/inference-net (toggle=ignored) тоже умеют off; deepseek без none
//    и runware без уровней отсеиваются. Самый дешёвый совместимый — scx-ai-gp.
{
  const offers = providerOffers(modelInfo)
  assert.ok(providerLevels({ reasoning: { supported_efforts: ['none', 'low'] } }).includes('off'))
  assert.ok(providerLevels({ capabilities: { reasoning_effort: { values: ['none', 'low'] } } }).includes('off'))
  assert.equal(offers[0].name, 'scx-ai-gp', 'scx самый дешёвый по цене')
  assert.equal(offers[0].top, true)
  const sel = selectPolzaOffer(offers)
  assert.equal(sel.provider, 'scx-ai-gp', 'самый дешёвый, кто умеет off+low+medium+high')
  assert.equal(sel.top_provider, 'scx-ai-gp')
  assert.deepEqual(sel.candidates.map((c) => c.provider), ['scx-ai-gp', 'reka'])
  assert.deepEqual(sel.pin, ['scx-ai-gp', 'reka'])
  assert.ok(providerLevels(modelInfo.providers.find((p) => p.name === 'scx-ai-gp')).includes('off'), 'scx off совместим')
  assert.ok(providerLevels(modelInfo.providers.find((p) => p.name === 'reka')).includes('off'))
}

// 2. Старый pinned не ограничивает автоматический выбор самого дешёвого;
//    он только фиксируется в метаданных для истории.
{
  const offers = providerOffers(modelInfo)
  assert.equal(selectPolzaOffer(offers).provider, 'scx-ai-gp')
  assert.equal(selectPolzaOffer(offers).pin[0], 'scx-ai-gp')
}

// 3. Метаданные и цены: реальный прайс scx-ai-gp в RUB/M
{
  const { rub, meta } = buildPriceMeta(modelInfo, { pinned: ['reka'], fetchedAt: '2026-12-23T10:45:00Z', source: 'test' })
  assert.equal(rub.input_miss, 12.20112)
  assert.equal(rub.input_hit, 0.305028)
  assert.equal(rub.output, 48.80448)
  assert.equal(meta.provider, 'scx-ai-gp')
  assert.equal(meta.top_provider, 'scx-ai-gp')
  assert.equal(meta.effort, 'low')
  assert.deepEqual(meta.efforts, ['off', 'low', 'medium', 'high'])
  assert.deepEqual(meta.pin, ['scx-ai-gp', 'reka'])
  assert.equal(meta.fetched_at, '2026-12-23T10:45:00Z')
  assert.deepEqual(meta.pinned, ['reka'])
}

// 4. mergePriceData сохраняет остальные модели и дописывает meta
{
  const raw = { rub_models: { 'polza/other': { input_miss: 1, input_hit: 0.5, output: 2 } }, models: { 'deepseek-official/deepseek-flash': { input_miss: 0.3 } } }
  const { rub, meta } = buildPriceMeta(modelInfo, { fetchedAt: '2026-12-23T10:45:00Z' })
  const next = mergePriceData(raw, { rub, meta })
  assert.equal(next.rub_models['polza/other'].input_miss, 1)
  assert.equal(next.models['deepseek-official/deepseek-flash'].input_miss, 0.3)
  assert.deepEqual(next.rub_models['polza/deepseek/deepseek-v4.1-flash-1214'], rub)
  assert.equal(next.polza.provider, 'scx-ai-gp')
  assert.equal(raw.rub_models['polza/deepseek/deepseek-v4.1-flash-1214'], undefined, 'исходный объект не мутируется')
}

console.log('AUTOROUTER PRICE SYNC TESTS PASSED')
