import assert from 'node:assert/strict'
import { buildRoutes, loadPriceData, AUTOROUTER_DEFAULTS } from './index.js'
import {
  chooseRoute,
  classify,
  estimatePromptTokens,
  fallbackChain,
  hasImageInput,
  isPeak,
} from './lib/router.js'

const routes = [
  { id: 'flash-polza', provider: 'polza', model: 'deepseek/deepseek-v4.1-flash-1214', quality: 'flash', vision: false, contextWindow: 1048576, maxOutputTokens: 131072,
    pricing: { prompt: 18.30168, cacheRead: 0.3660336, completion: 73.20672 } },
  { id: 'flash-official', provider: 'deepseek-official', model: 'deepseek-flash', quality: 'flash', vision: true, contextWindow: 1048576, maxOutputTokens: 384000,
    pricing: { prompt: 12.48, cacheRead: 0.25, completion: 49.9 }, peakPricing: { prompt: 24.96, cacheRead: 0.5, completion: 99.85 } },
  { id: 'pro-official', provider: 'deepseek-official', model: 'deepseek-v4-pro', quality: 'pro', vision: false, contextWindow: 1048576, maxOutputTokens: 384000,
    pricing: { prompt: 54.92, cacheRead: 1.83, completion: 164.76 }, peakPricing: { prompt: 109.84, cacheRead: 3.66, completion: 329.5 } },
]

const userMsg = (text) => ({ messages: [{ role: 'system', content: 'system prompt '.repeat(1000) }, { role: 'user', content: text }] })
const at = (utc) => new Date(`2026-12-22T${utc}:00Z`) // Tuesday
const offpeak = at('05:00')
const peak = at('07:00')

function choose(options, { state = null, now = offpeak } = {}) {
  return chooseRoute({ routes, options, state, now, peakWindows: [[1, 4], [6, 10]] })
}

// 1. Классификация
assert.equal(classify(userMsg('Привет, как дела?').messages).tier, 'simple')
assert.equal(classify(userMsg('Отрефактори этот модуль и исправь баг').messages).tier, 'complex')
assert.equal(classify(userMsg('Сделай параллельно по всем файлам').messages).tier, 'large')
assert.equal(classify(userMsg('Докажи теорему и выведи формулу').messages).tier, 'hard')
assert.equal(classify([{ role: 'user', content: 'x'.repeat(70000) }]).tier, 'hard')
assert.equal(hasImageInput([{ role: 'user', content: [{ type: 'image', mimeType: 'image/png' }] }]), true)

// 2. Короткая простая задача offpeak: по реальным ценам official дешевле Polza (reka)
{
  const d = choose(userMsg('Как дела?'))
  assert.equal(d.chosen.id, 'flash-official')
  assert.equal(d.tier, 'simple')
  assert.equal(d.kept, false)
}

// 2b. Та же задача в peak: official ×2, поэтому дешевле Polza (reka)
{
  const d = choose(userMsg('Как дела?'), { now: peak })
  assert.equal(d.chosen.id, 'flash-polza')
  assert.equal(d.tier, 'simple')
}

// 3. Сложная, но короткая в peak — Polza
{
  const d = choose(userMsg('Отрефактори этот модуль и исправь баг'), { now: peak })
  assert.equal(d.chosen.id, 'flash-polza')
  assert.equal(d.tier, 'complex')
}

// 4. Длинная сессия (large, offpeak) — официальный cache-hit
{
  const d = choose({ messages: [{ role: 'system', content: 's'.repeat(1500000) }, { role: 'user', content: 'параллельно по всем файлам ' + 'x'.repeat(3000) }] })
  assert.equal(d.tier, 'large')
  assert.equal(d.chosen.id, 'flash-official')
}

// 5. Hard — V4 Pro
{
  const d = choose(userMsg('Докажи теорему и выведи формулу'))
  assert.equal(d.tier, 'hard')
  assert.equal(d.chosen.id, 'pro-official')
}

// 6. Картинка — только vision-маршрут
{
  const d = choose({ messages: [{ role: 'user', content: [{ type: 'image', mimeType: 'image/png' }, { type: 'text', text: 'что на фото?' }] }] })
  assert.equal(d.chosen.id, 'flash-official')
  assert.equal(d.needImage, true)
}

// 7. Sticky: Polza уже использовалась с большим prompt; в peak официальный дорог — остаёмся на Polza
{
  const opts = { messages: [{ role: 'system', content: 's'.repeat(70000) }, { role: 'user', content: 'продолжай' }] }
  const d = choose(opts, { state: { routeId: 'flash-polza', lastPromptTokens: 80000 }, now: peak })
  assert.equal(d.chosen.id, 'flash-polza')
  assert.equal(d.kept, true)
  assert.ok(d.candidates.find((c) => c.id === 'flash-polza').cachedNow > 0)
}

// 8. При переходе на hard sticky-маршрут не мешает выбрать Pro
{
  const d = choose(userMsg('Докажи теорему и выведи формулу'), { state: { routeId: 'flash-polza', lastPromptTokens: 50000 } })
  assert.equal(d.chosen.id, 'pro-official')
}

// 9. Failover chain
{
  const d = choose(userMsg('Отрефактори модуль'), { now: peak })
  const chain = fallbackChain(d, routes)
  assert.deepEqual(chain.map((r) => r.id), ['flash-polza', 'flash-official'])
  const hard = fallbackChain(choose(userMsg('Докажи теорему')), routes)
  assert.deepEqual(hard.map((r) => r.id), ['pro-official', 'flash-official', 'flash-polza'])
}

// 10. Peak-окна
assert.equal(isPeak(at('02:00'), [[1, 4], [6, 10]]), true)
assert.equal(isPeak(at('05:00'), [[1, 4], [6, 10]]), false)
assert.equal(isPeak(at('07:00'), [[1, 4], [6, 10]]), true)
assert.equal(isPeak(new Date('2026-12-26T02:00:00Z'), [[1, 4], [6, 10]]), false) // суббота offpeak

// 11. Оценка prompt-токенов учитывает system, messages, tools
{
  const tokens = estimatePromptTokens({ system: 'a'.repeat(3500), messages: [{ role: 'user', content: 'b'.repeat(3500) }], tools: [{ name: 'x', description: 'c'.repeat(3500) }] })
  assert.ok(tokens >= 3000 && tokens <= 3200, `tokens=${tokens}`)
}

// 12. Реальные цены из /etc/x1o/model-prices.json: ключи prompt/cacheRead/completion, peak/offpeak, large → official
{
  const cfg = { ...AUTOROUTER_DEFAULTS, priceFile: '/etc/x1o/model-prices.json' }
  const { raw } = loadPriceData(cfg)
  const b = buildRoutes(cfg, raw)
  const byId = Object.fromEntries(b.routes.map((r) => [r.id, r]))
  for (const r of b.routes) {
    assert.ok(Number.isFinite(r.pricing.prompt) && r.pricing.prompt > 0, `${r.id} prompt`)
    assert.ok(Number.isFinite(r.pricing.cacheRead) && r.pricing.cacheRead > 0, `${r.id} cache`)
    assert.ok(Number.isFinite(r.pricing.completion) && r.pricing.completion > 0, `${r.id} completion`)
  }
  // 28.12.2026: цены Polza синхронизируются таймером (x1o-autorouter-prices), поэтому сверяем
  // маршрут с тем же источником, что и buildRoutes (rub_models), а не с зашитым снимком 23.12.
  const polzaRub = raw?.rub_models?.['polza/deepseek/deepseek-v4.1-flash-1214']
  if (polzaRub) {
    assert.ok(Math.abs(byId['flash-polza'].pricing.prompt - polzaRub.input_miss) < 0.0001, 'Polza prompt price = rub_models')
    assert.ok(Math.abs(byId['flash-polza'].pricing.cacheRead - polzaRub.input_hit) < 0.0001, 'Polza cache price = rub_models')
    assert.ok(Math.abs(byId['flash-polza'].pricing.completion - polzaRub.output) < 0.0001, 'Polza completion price = rub_models')
  } else {
    assert.ok(Math.abs(byId['flash-polza'].pricing.prompt - 18.30168) < 0.001, 'Polza real prompt price (reka)')
    assert.ok(Math.abs(byId['flash-polza'].pricing.cacheRead - 0.3660336) < 0.0001, 'Polza real cache price (reka)')
    assert.ok(Math.abs(byId['flash-polza'].pricing.completion - 73.20672) < 0.001, 'Polza real completion price (reka)')
  }
  if (raw?.polza?.provider) assert.ok(byId['flash-polza'].label.includes(raw.polza.provider), `label: ${byId['flash-polza'].label}`)
  const flashUsd = raw?.models?.['deepseek-official/deepseek-flash']
  if (flashUsd) {
    const usdRub = Number(raw?.usd_rub || AUTOROUTER_DEFAULTS.usdRub)
    assert.ok(Math.abs(byId['flash-official'].pricing.prompt - (Number(flashUsd.input_miss) / 2) * usdRub) < 0.01, 'official offpeak prompt = models/2')
    assert.ok(Math.abs(byId['flash-official'].peakPricing.prompt - Number(flashUsd.input_miss) * usdRub) < 0.01, 'official peak prompt = models')
  } else {
    assert.ok(Math.abs(byId['flash-official'].pricing.prompt - 12.48171) < 0.01)
    assert.ok(Math.abs(byId['flash-official'].peakPricing.prompt - 24.96342) < 0.01)
  }
  const large = {
    messages: [{ role: 'system', content: 's'.repeat(1500000) }, { role: 'user', content: 'параллельно по всем файлам' }],
  }
  const d = chooseRoute({ routes: b.routes, options: large, cfg, state: null, now: offpeak, peakWindows: b.peakWindows })
  assert.equal(d.tier, 'large')
  assert.equal(d.chosen.id, 'flash-official')
}

console.log('dsh-autorouter: все тесты пройдены')
