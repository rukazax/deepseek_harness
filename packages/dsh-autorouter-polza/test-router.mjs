import assert from 'node:assert/strict'
import { classify, priceAt, chooseRoute, classifyProviderFailure, estimatePromptTokens, parseCatalog, parseModel, analyze } from './lib/router.js'

// Небольшая синтетическая выборка каталога Polza для детерминированных тестов.
const RAW = [
  {
    id: 'openai/gpt-oss-20b', name: 'OpenAI: gpt-oss-20b', type: 'chat', icon_provider_slug: 'openai',
    context_length: 131072, max_completion_tokens: 65536,
    architecture: { input_modalities: ['text'] }, supported_parameters: ['tools', 'reasoning'],
    top_provider: {
      supported_parameters: ['tools', 'reasoning'],
      reasoning: { supported_efforts: ['high', 'medium', 'low'], mandatory: false },
    },
    providers: [
      { name: 'cheap/fp4', is_unofficial: false, context_length: 131072, max_completion_tokens: 65536,
        supported_parameters: ['tools', 'reasoning'],
        pricing: { prompt_per_million: '2.09', completion_per_million: '10.46', input_cache_read_per_million: '1.05' } },
      { name: 'big/openai', is_unofficial: false, context_length: 131072, max_completion_tokens: 65536,
        supported_parameters: ['tools', 'reasoning'],
        pricing: { prompt_per_million: '5', completion_per_million: '20', input_cache_read_per_million: '0.5' } },
    ],
  },
  {
    id: 'deepseek/deepseek-v4.1-flash-1214', name: 'DeepSeek: DeepSeek V4.1 Flash 1214', type: 'chat', icon_provider_slug: 'deepseek',
    context_length: 1048576, max_completion_tokens: 262144,
    architecture: { input_modalities: ['text', 'image'] }, supported_parameters: ['tools', 'reasoning'],
    top_provider: {
      supported_parameters: ['tools', 'reasoning'],
      reasoning: { supported_efforts: ['max', 'high', 'low', 'none'], mandatory: false },
    },
    providers: [
      { name: 'deepseek', is_unofficial: false, context_length: 1048576, max_completion_tokens: 262144,
        supported_parameters: ['tools', 'reasoning'],
        pricing: { prompt_per_million: '18.46', completion_per_million: '73.85', input_cache_read_per_million: '0.369',
          overrides: [{ utc_days: ['monday'], utc_start: 100, utc_end: 400, prompt_per_million: '36.92', completion_per_million: '147.7', input_cache_read_per_million: '0.738' }] } },
      { name: 'relace/prime', is_unofficial: false, context_length: 1048576, max_completion_tokens: 262144,
        supported_parameters: ['tools', 'reasoning'],
        pricing: { prompt_per_million: '2.4', completion_per_million: '12', input_cache_read_per_million: '0.1' } },
    ],
  },
  {
    id: 'qwen/qwen4-35b-a3b', name: 'Qwen: Qwen4 35B A3B', type: 'chat', icon_provider_slug: 'qwen',
    context_length: 1048576, max_completion_tokens: 262144,
    architecture: { input_modalities: ['text'] }, supported_parameters: ['tools', 'reasoning'],
    top_provider: {
      supported_parameters: ['tools', 'reasoning'],
      reasoning: { supported_efforts: ['max', 'high', 'low', 'none'], mandatory: false },
    },
    providers: [
      { name: 'qwen/cheap', is_unofficial: false, context_length: 1048576, max_completion_tokens: 262144,
        supported_parameters: ['tools', 'reasoning'],
        pricing: { prompt_per_million: '2.95', completion_per_million: '17.72', input_cache_read_per_million: '0.148' } },
    ],
  },
]

const catalog = parseCatalog(RAW)
const now = new Date('2026-12-21T12:00:00Z') // Monday 12:00 UTC — вне пикового окна
const cfg = {}
const opts = (text, extra = {}) => ({
  provider: 'autorouter-polza', model: 'auto',
  messages: [{ role: 'user', content: [{ type: 'text', text }] }], ...extra,
})

// 1. Каталог и классификация
assert.equal(catalog.length, 3)
assert.equal(parseModel(RAW[0]).supportsTools, true)
assert.equal(classify(opts('привет').messages, cfg).tier, 'simple')
assert.equal(classify(opts('отрефактори этот модуль и найди причину').messages, cfg).tier, 'complex')
assert.equal(classify(opts('x'.repeat(50000)).messages, cfg).tier, 'large')
const withInstruction = {
  messages: [
    { role: 'user', content: [{ type: 'text', text: 'привет' }], source: { kind: 'user' } },
    { role: 'user', content: [{ type: 'text', text: 'x'.repeat(50000) }], source: { kind: 'agent-instructions' } },
  ],
}
assert.equal(analyze(withInstruction.messages, cfg).chars, 6, 'system-reminder не должен определять ступень')
console.log('catalog/classify ok')

// 2. Цена с тарифным окном
const deepseekModel = catalog.find((m) => m.id === 'deepseek/deepseek-v4.1-flash-1214')
const deepseekProvider = deepseekModel.providers.find((p) => p.name === 'deepseek')
assert.equal(priceAt(deepseekProvider.pricing, new Date('2026-12-21T02:00:00Z')).prompt, 36.92)
assert.equal(priceAt(deepseekProvider.pricing, new Date('2026-12-21T12:00:00Z')).prompt, 18.46)
// окно 10:00–24:00 (utc_end=0) и день недели
const overnight = { prompt: 1, completion: 2, cacheRead: 3, overrides: [
  { utcDays: ['monday'], utcStart: 1000, utcEnd: 0, prompt: 99, completion: 123, cacheRead: 1.5 },
] }
assert.equal(priceAt(overnight, new Date('2026-12-21T23:00:00Z')).prompt, 99)
assert.equal(priceAt(overnight, new Date('2026-12-22T01:00:00Z')).prompt, 1)
console.log('priceAt ok')

// 3. Простой свежий запрос — самая дешёвая модель cheapest/fp4
let r = chooseRoute({ catalog, options: opts('ответь одним словом ок'), cfg, cacheShare: 0, now })
assert.equal(r.model.id, 'openai/gpt-oss-20b')
assert.equal(r.provider.name, 'cheap/fp4')
console.log('simple fresh ->', r.model.id, '@', r.provider.name, r.cost.toFixed(5))

// 4. Сложная ступень -> пул complex; самый дешёвый там deepseek@relace
let rc = chooseRoute({ catalog, options: opts('отрефактори архитектуру и докажи почему не работает'), cfg, cacheShare: 0, now })
assert.equal(rc.tier, 'complex')
assert.equal(rc.model.id, 'deepseek/deepseek-v4.1-flash-1214')
assert.equal(rc.provider.name, 'relace/prime')
console.log('complex ->', rc.model.id, '@', rc.provider.name)

// 5. Большой контекст: gpt-oss-20b (131k) отсекается, deepseek (1M) подходит
let rl = chooseRoute({ catalog, options: opts('а'.repeat(300000)), cfg, cacheShare: 0.98, now })
assert.ok(rl.model.contextLength >= 400000 || rl.promptTokens > 131072)
assert.equal(rl.model.id, 'deepseek/deepseek-v4.1-flash-1214')
assert.equal(rl.provider.name, 'relace/prime', 'при сильном кэше relace дешевле deepseek')
console.log('large cached ->', rl.model.id, '@', rl.provider.name, 'cache', rl.cacheShare)

// 6. Sticky: прошлый маршрут сохраняется для кэша
let rs = chooseRoute({ catalog, options: opts('ещё вопрос'), cfg, previous: { modelId: r.model.id, provider: r.provider.name, tier: r.tier }, cacheShare: 0.5, now })
assert.equal(rs.kept, true)
assert.equal(rs.model.id, r.model.id)
assert.equal(rs.provider.name, r.provider.name)
assert.equal(rs.cacheShare, 0.5, 'у сохранённого маршрута остаётся фактический cacheShare')
console.log('sticky ok')

// 7. Уровень max отсекает модель без max
let rm = chooseRoute({ catalog, options: opts('ответь ок', { reasoningEffort: 'max' }), cfg, cacheShare: 0, now })
assert.ok(rm.model.reasoningEfforts.includes('max'))
console.log('max effort ->', rm.model.id)

// 7a. Эскалация ступени сбрасывает cacheShare: кэш старой модели не переносится
let re = chooseRoute({ catalog, options: opts('отрефактори архитектуру и докажи почему не работает'), cfg, previous: { modelId: r.model.id, provider: r.provider.name, tier: r.tier }, cacheShare: 0.95, now })
assert.equal(re.kept, false)
assert.equal(re.cacheShare, 0, 'новый маршрут не должен оцениваться по кэшу прошлой модели')
console.log('sticky escalation cache reset ok')

// 7b. Исключённый провайдер тоже даёт новый маршрут без cacheShare
let rx0 = chooseRoute({ catalog, options: opts('ещё вопрос'), cfg, previous: { modelId: r.model.id, provider: r.provider.name, tier: r.tier }, cacheShare: 0.9, now, excludeProviders: new Set(['cheap/fp4']) })
assert.equal(rx0.kept, false)
assert.equal(rx0.cacheShare, 0)
console.log('excluded-provider cache reset ok')

// 8. Исключение провайдера (fallback) — берётся следующий по цене
let rx = chooseRoute({ catalog, options: opts('ответь ок'), cfg, cacheShare: 0, now, excludeProviders: new Set(['cheap/fp4']) })
assert.notEqual(rx.provider.name, 'cheap/fp4')
assert.equal(rx.model.id, 'deepseek/deepseek-v4.1-flash-1214')
console.log('excludeProviders ->', rx.model.id, '@', rx.provider.name)

// 8a. Исключение модели на время запроса (например, после CONTEXT_WINDOW_EXCEEDED)
let rxm = chooseRoute({ catalog, options: opts('привет'), cfg, cacheShare: 0, now, excludeModels: new Set(['openai/gpt-oss-20b']) })
assert.notEqual(rxm.model.id, 'openai/gpt-oss-20b')
console.log('excludeModels ->', rxm.model.id)

// 9. Оценка токенов и окно контекста
const est = estimatePromptTokens(opts('x'.repeat(300000)), cfg)
assert.ok(est > 80000 && est < 110000)
let rcap = chooseRoute({ catalog, options: opts('x'.repeat(300000), { maxTokens: 8192 }), cfg, cacheShare: 0, now })
assert.ok(rcap.promptTokens + rcap.completionTokens <= rcap.ctxWindow)
console.log('estimate/context ok, est=', est)

// 10. Неофициальные провайдеры по умолчанию исключены
const unofficialCatalog = parseCatalog([{ ...RAW[0], providers: [{ ...RAW[0].providers[0], name: 'darkbloom/fp4', is_unofficial: true }] }])
assert.equal(chooseRoute({ catalog: unofficialCatalog, options: opts('привет'), cfg, cacheShare: 0, now }), null)
assert.ok(chooseRoute({ catalog: unofficialCatalog, options: opts('привет'), cfg: { ...cfg, allowUnofficialProviders: true }, cacheShare: 0, now }))
console.log('unofficial filter ok')

// 11. Классификация ошибок: отмена/локальные ошибки не считаются сбоем провайдера
assert.equal(classifyProviderFailure({ code: 'ABORTED' }).action, 'abort')
assert.equal(classifyProviderFailure({ code: 'X', signalAborted: true }).action, 'abort')
assert.equal(classifyProviderFailure({ code: 'MISSING_CREDENTIAL' }).action, 'fail-fast')
assert.equal(classifyProviderFailure({ code: 'AUTH' }).action, 'fail-fast')
assert.equal(classifyProviderFailure({ code: 'CONTEXT_WINDOW_EXCEEDED' }).action, 'retry')
assert.equal(classifyProviderFailure({ code: 'CONTEXT_WINDOW_EXCEEDED' }).cooldown, false)
assert.equal(classifyProviderFailure({ code: 'SERVER' }).cooldown, true)
assert.equal(classifyProviderFailure({ code: 'INVALID_REQUEST', message: '{"metadata":{"raw":"at most 64 tools are allowed","provider_name":"Darkbloom"}}' }).toolsLimit, true)
assert.equal(classifyProviderFailure({ code: 'INVALID_REQUEST', message: 'random tool wording is not a limit' }).toolsLimit, false)
console.log('failure classifier ok')

// 12. Нерублёвая валюта не сравнивается с рублёвыми ценами
const usdCatalog = parseCatalog([{ ...RAW[0], providers: [{ ...RAW[0].providers[0], pricing: { ...RAW[0].providers[0].pricing, currency: 'USD' } }] }])
assert.equal(chooseRoute({ catalog: usdCatalog, options: opts('привет'), cfg, cacheShare: 0, now }), null)
console.log('currency filter ok')

console.log('ALL OK')
