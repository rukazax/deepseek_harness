// AutoRouter 1.2.6 — метка «⍟AutoRouter» (⍟ перед названием)
/**
 * dsh-autorouter 1.2.6 — экономичный виртуальный провайдер `autorouter` (модель `auto`).
 *
 * Выбирает не «самую дешёвую модель вообще», а самый дешёвый маршрут среди
 * совместимых по качеству под задачу:
 *   simple / complex → DeepSeek V4.1 Flash: Polza `relace/prime` (дёшево на uncached)
 *                      или официальный DeepSeek Flash (дёшево на cache-read);
 *   large            → Flash с горизонтом длинной сессии: обычно официальный cache-hit;
 *   hard             → DeepSeek V4 Pro (официальный), только для тяжёлых задач;
 *   image            → официальный DeepSeek Flash (vision);
 *   purpose          → Polza `relace/prime` low (служебные вызовы, без sticky-состояния).
 *
 * Кэш сохраняется sticky-маршрутом сессии: прошлый prompt считается закэшированным
 * префиксом; смена провайдера — только при выигрыше больше switchMargin. При отказе
 * (AUTH/QUOTA/429/5xx/сеть/таймаут/… ) — резервный маршрут без потери задачи.
 * Ручной выбор любого провайдера/модели в пикере сохраняется: `autorouter/auto`
 * лишь модель по умолчанию для новых сессий. Уровень рассуждения можно выбрать
 * вручную (off/low/medium/high/max); по умолчанию — low. Для Polza AutoRouter
 * сам выставляет modelProviders на самого дешёвого совместимого подпровайдера
 * (по данным /etc/x1o/model-prices.json → polza.pin).
 *
 * Ядро DSH не патчится; цены читаются из /etc/x1o/model-prices.json.
 */

import { appendFileSync, mkdirSync, readFileSync, renameSync, statSync, writeFileSync } from 'node:fs'
import { dirname } from 'node:path'
import {
  DEFAULTS as ROUTER_DEFAULTS,
  chooseRoute,
  classify,
  fallbackChain,
  hasImageInput,
  isPeak,
  priceFor,
} from './lib/router.js'

export const name = 'dsh-autorouter'
export const inject = ['llm']

const PROVIDER = 'autorouter'
const MODEL = 'auto'
const VERSION = (() => {
  try { return JSON.parse(readFileSync(new URL('./package.json', import.meta.url), 'utf8')).version || 'unknown' } catch { return 'unknown' }
})()

const USD_RUB_DEFAULT = 83.2114
const LOG_MAX_BYTES = 4 * 1024 * 1024
const ROUTE_SEP = ' → '
const MODEL_LABEL = '⍟AutoRouter'
// Уровни, которые AutoRouter объявляет в пикере. low первым: session-title
// выбирает efforts[0], а по умолчанию у AutoRouter именно low.
const ADVERTISED_EFFORTS = ['low', 'off', 'medium', 'high', 'max']
const EFFORT_INFO = {
  low: { name: 'Низкий', description: 'Низкий уровень рассуждения (по умолчанию). Polza — low, official DeepSeek — low.' },
  off: { name: 'Выкл', description: 'Без рассуждения. Polza — off (none), official DeepSeek — off.' },
  medium: { name: 'Средний', description: 'Средний уровень. Polza — medium; official DeepSeek не имеет medium и получает low.' },
  high: { name: 'Высокий', description: 'Высокий уровень. Polza — high, official DeepSeek — high.' },
  max: { name: 'Максимальный', description: 'Максимальный уровень. official DeepSeek — max; Polza — high (самый дешёвый подпровайдер не объявляет max).' },
}

const DEFAULTS = {
  log: '/var/log/dsh-autorouter.log',
  stateFile: '/var/lib/dsh-autorouter/state.json',
  priceFile: '/etc/x1o/model-prices.json',
  usdRub: USD_RUB_DEFAULT,
  peakWindowsUtc: [[1, 4], [6, 10]],
  defaultMaxTokens: 131072,
  contextWindow: 1048576,
  cooldownMs: 120000,
  maxSessions: 300,
  ...ROUTER_DEFAULTS,
  failoverCodes: [
    'AUTH', 'INVALID_CREDENTIAL', 'QUOTA', 'ACCOUNT_QUOTA', 'TIMEOUT', 'NO_ADAPTER',
    'HTTP_401', 'HTTP_403', 'HTTP_429', 'NETWORK', 'RATE_LIMIT', 'SERVER', 'TRANSPORT',
    'STREAM_CLOSED', 'DISCOVERY_FAILED', 'DISCOVERY_UNSUPPORTED', 'INVALID_RESPONSE',
    'EMPTY_RESPONSE', 'HTTP_402', 'HTTP_500', 'HTTP_502', 'HTTP_503', 'HTTP_504', 'PROVIDER_ERROR',
    'CONTEXT_WINDOW_EXCEEDED',
    // 28.12.2026: Polza вернула 400 INVALID_REQUEST на крупном prompt (официальный Flash тот же запрос
    // принимает). Без этого кода AutoRouter писал «запасного хода нет» и не пробовал резерв.
    'INVALID_REQUEST',
    // Polza оборачивает коды провайдера в POLZA_* (AUTH/QUOTA/ACCOUNT_QUOTA/ACCOUNT_SIGN_IN_REQUIRED,
    // PAYMENT_REQUIRED при 402) — без них сбой Polza не считался switchable.
    'POLZA_AUTH', 'POLZA_QUOTA', 'POLZA_ACCOUNT_QUOTA', 'POLZA_ACCOUNT_SIGN_IN_REQUIRED',
    'POLZA_PAYMENT_REQUIRED', 'PAYMENT_REQUIRED', 'INSUFFICIENT_BALANCE', 'PI_AI_ERROR', 'UNKNOWN',
  ],
  // ru: базовые маршруты; цены подставляются из priceFile.
  routes: {
    flashPolza: { id: 'flash-polza', provider: 'polza', model: 'deepseek/deepseek-v4.1-flash-1214', quality: 'flash', vision: false },
    flashOfficial: { id: 'flash-official', provider: 'deepseek-official', model: 'deepseek-flash', quality: 'flash', vision: true },
    proOfficial: { id: 'pro-official', provider: 'deepseek-official', model: 'deepseek-v4-pro', quality: 'pro', vision: false },
  },
  priceDefaults: {
    usdRub: USD_RUB_DEFAULT,
    official: {
      flash: { peak: { input: 0.30, cache: 0.006, output: 1.20 }, offpeak: { input: 0.15, cache: 0.003, output: 0.60 } },
      pro: { peak: { input: 1.32, cache: 0.044, output: 3.96 }, offpeak: { input: 0.66, cache: 0.022, output: 1.98 } },
    },
    // 23.12.2026: реальный прайс Polza-провайдера, совместимого с low+off (reka);
    // синхронизируется scripts/sync-polza-price.mjs из /api/v1/models/<model>.
    polzaFlash: { prompt: 18.30168, cacheRead: 0.3660336, completion: 73.20672 },
  },
}

function num(v, fallback = 0) {
  const n = Number(v)
  return Number.isFinite(n) ? n : fallback
}

/** Прочитать цены из /etc/x1o/model-prices.json; при ошибке — встроенные значения. */
export function loadPriceData(cfg) {
  try {
    const raw = JSON.parse(readFileSync(cfg.priceFile, 'utf8'))
    return { raw, ok: true }
  } catch {
    return { raw: null, ok: false }
  }
}

/** Собрать маршруты с ценами в RUB/M. */
export function buildRoutes(cfg, raw) {
  const usdRub = num(raw?.usd_rub, num(cfg.usdRub, USD_RUB_DEFAULT))
  const official = raw?.models || {}
  const rubModels = raw?.rub_models || {}
  const flashUsd = official['deepseek-official/deepseek-flash']
  const proUsd = official['deepseek-official/deepseek-v4-pro']
  const polzaRub = rubModels['polza/deepseek/deepseek-v4.1-flash-1214']
  const conv = (u) => ({
    prompt: num(u?.input_miss, 0) * usdRub,
    cacheRead: num(u?.input_hit, 0) * usdRub,
    completion: num(u?.output, 0) * usdRub,
  })
  const flashOff = flashUsd ? conv({ input_miss: num(flashUsd.input_miss) / 2, input_hit: num(flashUsd.input_hit) / 2, output: num(flashUsd.output) / 2 }) : null
  const flashPeak = flashUsd ? conv(flashUsd) : null
  const proOff = proUsd ? conv({ input_miss: num(proUsd.input_miss) / 2, input_hit: num(proUsd.input_hit) / 2, output: num(proUsd.output) / 2 }) : null
  const proPeak = proUsd ? conv(proUsd) : null
  const polza = polzaRub
    ? { prompt: num(polzaRub.input_miss, 18.30168), cacheRead: num(polzaRub.input_hit, 0.3660336), completion: num(polzaRub.output, 73.20672) }
    : cfg.priceDefaults.polzaFlash
  const polzaProvider = typeof raw?.polza?.provider === 'string' ? raw.polza.provider : ''

  const routes = [
    {
      ...cfg.routes.flashPolza,
      label: `DeepSeek Flash @ Polza${polzaProvider ? ` (${polzaProvider})` : ''}`,
      contextWindow: 1048576,
      maxOutputTokens: 131072,
      pricing: { prompt: polza.prompt, cacheRead: polza.cacheRead, completion: polza.completion },
    },
    {
      ...cfg.routes.flashOfficial,
      label: 'DeepSeek Flash @ official DeepSeek API',
      contextWindow: 1048576,
      maxOutputTokens: 384000,
      pricing: flashOff || { prompt: 12.48, cacheRead: 0.25, completion: 49.9 },
      peakPricing: flashPeak || { prompt: 24.96, cacheRead: 0.5, completion: 99.85 },
    },
    {
      ...cfg.routes.proOfficial,
      label: 'DeepSeek V4 Pro @ official DeepSeek API',
      contextWindow: 1048576,
      maxOutputTokens: 384000,
      pricing: proOff || { prompt: 54.92, cacheRead: 1.83, completion: 164.76 },
      peakPricing: proPeak || { prompt: 109.84, cacheRead: 3.66, completion: 329.5 },
    },
  ]
  return { routes, usdRub, peakWindows: raw?.peak_windows_utc || cfg.peakWindowsUtc }
}

function rotateLog(file) {
  try {
    if (statSync(file).size > LOG_MAX_BYTES) renameSync(file, `${file}.1`)
  } catch { /* файла ещё нет */ }
}

export function apply(ctx, config = {}) {
  const cfg = {
    ...DEFAULTS,
    ...config,
    futureCalls: { ...DEFAULTS.futureCalls, ...(config.futureCalls || {}) },
    outputTokens: { ...DEFAULTS.outputTokens, ...(config.outputTokens || {}) },
    efforts: { ...DEFAULTS.efforts, ...(config.efforts || {}) },
    pools: { ...DEFAULTS.pools, ...(config.pools || {}) },
    routes: { ...DEFAULTS.routes, ...(config.routes || {}) },
    priceDefaults: {
      ...DEFAULTS.priceDefaults,
      ...(config.priceDefaults || {}),
      official: { ...DEFAULTS.priceDefaults.official, ...((config.priceDefaults || {}).official || {}) },
      polzaFlash: { ...DEFAULTS.priceDefaults.polzaFlash, ...((config.priceDefaults || {}).polzaFlash || {}) },
    },
    hardMarkers: config.hardMarkers || DEFAULTS.hardMarkers,
    complexMarkers: config.complexMarkers || DEFAULTS.complexMarkers,
    parallelMarkers: config.parallelMarkers || DEFAULTS.parallelMarkers,
    failoverCodes: config.failoverCodes || DEFAULTS.failoverCodes,
  }

  const log = (line) => {
    try {
      const file = cfg.log
      try { mkdirSync(dirname(file), { recursive: true }) } catch { /* ignore */ }
      try { rotateLog(file) } catch { /* ignore */ }
      appendFileSync(file, `${new Date().toISOString()} ${line}\n`)
    } catch { /* журнал не должен ломать запрос */ }
  }

  // ---------- состояние сессий (sticky-маршрут и реальный prompt) ----------
  const sessions = new Map()
  function loadState() {
    try {
      const data = JSON.parse(readFileSync(cfg.stateFile, 'utf8'))
      for (const [id, st] of Object.entries(data.sessions || {})) {
        if (st && typeof st === 'object') sessions.set(id, st)
      }
    } catch { /* первый запуск */ }
  }
  function saveState() {
    try {
      mkdirSync(dirname(cfg.stateFile), { recursive: true })
      const sorted = [...sessions.entries()].sort((a, b) => (b[1].updatedAt || 0) - (a[1].updatedAt || 0)).slice(0, Math.max(10, cfg.maxSessions))
      sessions.clear()
      for (const [id, st] of sorted) sessions.set(id, st)
      const tmp = `${cfg.stateFile}.tmp`
      writeFileSync(tmp, JSON.stringify({ version: 1, sessions: Object.fromEntries(sessions) }), { mode: 0o600 })
      renameSync(tmp, cfg.stateFile)
    } catch { /* состояние не должно ломать запрос */ }
  }
  loadState()

  // ---------- цены/маршруты ----------
  function currentRoutes() {
    const { raw } = loadPriceData(cfg)
    return { ...buildRoutes(cfg, raw), raw }
  }

  // ---------- автоматический выбор самого дешёвого подпровайдера Polza ----------
  // Polza-плагин DSH берёт modelProviders[model] из prefs в момент запроса и
  // отправляет provider.only/order. AutoRouter выставляет этот список через
  // HTTP API плагина (POST /api/polza/model-providers) по данным polza.pin из
  // /etc/x1o/model-prices.json: самый дешёвый совместимый провайдер первым.
  let connectionRef
  let lastPinKey = ''
  let pinInFlight = null
  let pinWarned = false

  function desiredPolzaProviders(meta) {
    const need = ['off', 'low', 'medium', 'high']
    const pin = Array.isArray(meta?.pin) ? meta.pin.map(String).filter(Boolean) : []
    if (pin.length > 0) return [...new Set(pin)]
    const candidates = Array.isArray(meta?.candidates) ? meta.candidates : []
    return [...new Set(candidates
      .filter((c) => Array.isArray(c.levels) && need.every((level) => c.levels.includes(level)))
      .sort((a, b) => num(a.score, Infinity) - num(b.score, Infinity))
      .map((c) => String(c.provider || ''))
      .filter(Boolean))]
  }

  async function ensurePolzaPin(meta) {
    if (!meta || !connectionRef) return
    const desired = desiredPolzaProviders(meta)
    if (desired.length === 0) return
    const key = desired.join(',')
    if (key === lastPinKey) return
    if (pinInFlight) return pinInFlight
    pinInFlight = (async () => {
      try {
        const handler = connectionRef.createSharedFetchHandler('/api')
        const model = String(meta.model || cfg.routes.flashPolza.model)
        const url = `http://127.0.0.1/api/polza/model-providers?model=${encodeURIComponent(model)}`
        const res = await handler.fetch(new Request(url, {
          method: 'POST',
          headers: { 'content-type': 'application/json' },
          body: JSON.stringify({ providers: desired }),
        }), connectionRef.browserPeer)
        const text = await res.text()
        if (!res.ok) throw new Error(`HTTP ${res.status} ${text.slice(0, 200)}`)
        lastPinKey = key
        log(`POLZA-PIN model=${model} providers=${desired.join(',')}`)
      } catch (error) {
        const msg = String(error?.message || error).slice(0, 200)
        if (!pinWarned) {
          pinWarned = true
          log(`POLZA-PIN-FAIL ${msg}`)
        }
      } finally {
        pinInFlight = null
      }
    })()
    return pinInFlight
  }

  const cooldown = new Map() // provider -> until ms
  const nowMs = () => Date.now()
  // Текущий маршрут для подсказки в пикере: session key -> { routeId, label, at }.
  const activeLabels = new Map()
  const lastLabels = new Map()
  const routeLabel = (route) => String(route.id || route.provider || '')
  function usableRoutes(routes, now = new Date()) {
    // Провайдер в cooldown исключается (резерв — другие провайдеры); если доступных нет — возвращаем все.
    const t = now.getTime()
    const usable = routes.filter((r) => !(cooldown.get(r.provider) > t))
    return usable.length > 0 ? usable : routes
  }
  function sessionKeyOf(options) {
    return options.sessionId === undefined || options.sessionId === null ? '__default__' : String(options.sessionId)
  }
  function refreshCatalogLabels() {
    try { ctx.llm?.emitAdaptersUpdated?.() } catch { /* каталог обновится при следующем чтении */ }
  }
  function setSessionRoute(sessionKey, routeId, label) {
    if (!sessionKey || !routeId) return
    activeLabels.set(sessionKey, { routeId: String(routeId), label: String(label || routeId), at: nowMs() })
    lastLabels.set(sessionKey, { routeId: String(routeId), label: String(label || routeId), at: nowMs() })
    refreshCatalogLabels()
  }
  function sortedActiveLabels() {
    return [...activeLabels.values()].sort((a, b) => (b.at || 0) - (a.at || 0))
  }
  const ROUTE_TITLES = { 'flash-polza': 'Polza', 'flash-official': 'DeepSeek API', 'pro-official': 'V4 Pro' }
  const routeTitle = (id) => ROUTE_TITLES[id] || id
  function routeBadgeFor() {
    const picked = sortedActiveLabels()[0]
    if (!picked) return undefined
    const raw = String(picked.label || '')
    const text = raw.split(ROUTE_SEP).map(routeTitle).join(ROUTE_SEP)
    return { text, tone: raw.includes(ROUTE_SEP) ? 'warning' : 'info' }
  }
  /** После сбоя помечаем провайдера в cooldown, чтобы badge показывал и сбойный, и резервный маршрут. */
  function markCooldown(sessionKey, failedRouteId, nextRouteId) {
    const prev = activeLabels.get(sessionKey)
    const base = prev ? prev.label : String(failedRouteId)
    const parts = base.split(ROUTE_SEP)
    if (parts[parts.length - 1] === String(nextRouteId)) {
      setSessionRoute(sessionKey, String(nextRouteId), base)
      return
    }
    const label = parts.includes(String(failedRouteId)) ? `${base}${ROUTE_SEP}${nextRouteId}` : `${base}${ROUTE_SEP}${failedRouteId}${ROUTE_SEP}${nextRouteId}`
    setSessionRoute(sessionKey, String(nextRouteId), label)
  }

  function stateFor(options) {
    if (options.purpose) return null
    const id = options.sessionId === undefined || options.sessionId === null ? '__default__' : String(options.sessionId)
    return sessions.get(id) || null
  }
  function sessionKey(options) {
    return options.sessionId === undefined || options.sessionId === null ? '__default__' : String(options.sessionId)
  }

  function decide(options, now = new Date()) {
    const prices = currentRoutes()
    const routes = usableRoutes(prices.routes, now)
    const state = stateFor(options)
    const decision = chooseRoute({
      routes,
      options,
      cfg,
      state,
      now,
      peakWindows: prices.peakWindows,
    })
    return { decision, routes, prices, state }
  }

  const logDecision = (decision, options, effort, extra = '') => {
    const cand = decision.candidates.map((c) => `${c.id}:${c.projected.toFixed(4)}${c.current ? '*' : ''}`).join(' ')
    log(
      `ROUTE tier=${decision.tier} chosen=${decision.chosen.id} effort=${effort} routeEffort=${effortForRoute(decision.chosen, effort)}` +
      ` prompt≈${decision.promptTokens} out≈${decision.outputTokens} costNow≈${decision.costNow.toFixed(4)}₽` +
      ` projected≈${decision.projected.toFixed(4)}₽ kept=${decision.kept}` +
      ` candidates=[${cand}]` +
      `${options.purpose ? ` purpose=${options.purpose}` : ''}` +
      `${decision.needImage ? ' image=1' : ''}` +
      `${extra ? ` ${extra}` : ''}` +
      ` reason="${decision.tierInfo.reason}"`,
    )
  }
  function noteChosen(options, decision) {
    // Метка выбранного маршрута — для badge/подсказки в пикере; при прошлом сбое остаётся и прежний провайдер.
    const key = sessionKeyOf(options)
    if (!key) return
    const routeId = String(decision.chosen.id || '')
    const prev = activeLabels.get(key)
    const failed = prev && prev.routeId !== routeId
    const label = prev === undefined
      ? routeId
      : (prev.routeId === routeId ? prev.label : `${prev.routeId}${ROUTE_SEP}${routeId}`)
    if (prev && prev.routeId === routeId && lastLabels.get(key)?.label === label) return
    setSessionRoute(key, routeId, label)
    if (failed) log(`FAILOVER-ACTIVE ${prev.routeId}${ROUTE_SEP}${routeId}`)
  }

  function recordUsage(route, options, usage) {
    if (!usage || options.purpose) return
    const input = num(usage.inputTokens ?? usage.uncachedInputTokens ?? usage.prompt_tokens ?? 0)
    const cacheRead = num(usage.cacheReadTokens ?? usage.cache_read_input_tokens ?? 0)
    const cacheWrite = num(usage.cacheWriteTokens ?? usage.cache_write_tokens ?? 0)
    const output = num(usage.outputTokens ?? usage.completion_tokens ?? 0)
    const totalPrompt = input + cacheRead + cacheWrite
    if (totalPrompt <= 0 && output <= 0) return
    // Реальная стоимость: если провайдер вернул usage.cost_rub/cost — берём её;
    // иначе считаем по реальному прайсу маршрута (Polza — reka, official — API).
    const realCost = num(usage.costRub ?? usage.cost_rub ?? usage.cost, 0)
    const price = priceFor(route, new Date(), cfg.peakWindowsUtc)
    const estCost = (input * price.prompt + cacheRead * price.cacheRead + cacheWrite * price.prompt + output * price.completion) / 1e6
    const cost = realCost > 0 ? realCost : estCost
    const id = sessionKey(options)
    const prev = sessions.get(id) || {}
    const next = {
      ...prev,
      routeId: route.id,
      provider: route.provider,
      model: route.model,
      lastPromptTokens: totalPrompt > 0 ? totalPrompt : num(prev.lastPromptTokens, 0),
      lastInputTokens: input,
      lastCacheReadTokens: cacheRead,
      lastOutputTokens: output,
      lastCostRub: Number(cost.toFixed(6)),
      lastCostSource: realCost > 0 ? 'reported' : 'price',
      totalCostRub: Number((num(prev.totalCostRub, 0) + cost).toFixed(6)),
      calls: num(prev.calls, 0) + 1,
      tier: prev.tier,
      updatedAt: nowMs(),
    }
    sessions.set(id, next)
    saveState()
    log(`USAGE route=${route.id} in=${input} cache=${cacheRead} out=${output} promptTotal=${totalPrompt} cost≈${cost.toFixed(4)}₽${realCost > 0 ? ' (reported)' : ''} session=${id.slice(0, 28)}`)
  }

  // ---------- стрим и failover ----------
  const isContentChunk = (chunk) => {
    if (chunk == null || typeof chunk !== 'object') return false
    if (chunk.type === 'finish' || chunk.type === 'usage') return false
    if (typeof chunk.text === 'string' && chunk.text.length > 0) return true
    if (typeof chunk.reasoning === 'string' && chunk.reasoning.length > 0) return true
    if (chunk.toolCall || chunk.image || chunk.audio || chunk.block) return true
    return /text|delta|reason|think|tool|content/i.test(String(chunk.type || ''))
  }
  const failureOf = (chunk) => chunk?.type === 'finish' && chunk.reason?.kind === 'error' ? chunk.reason.failure : undefined

  async function* attempt(options, route, effort, onUsage) {
    const head = []
    let contentSeen = false
    let iter
    try {
      iter = ctx.llm.stream({
        ...options,
        provider: route.provider,
        model: route.model,
        reasoningEffort: effortForRoute(route, effort),
      })[Symbol.asyncIterator]()
    } catch (error) {
      return { failure: { code: String(error?.code || '') }, error }
    }
    try {
      for (;;) {
        const { value, done } = await iter.next()
        if (done) break
        if (value?.type === 'usage') onUsage(value.usage)
        if (contentSeen) {
          // Сбой после начала ответа: переключить провайдера в этом же стриме уже нельзя
          // (частичный текст не дублируем), но помечаем провайдера в cooldown, чтобы
          // следующий запрос сразу ушёл на резерв.
          const lateFailure = failureOf(value)
          if (lateFailure) {
            const lateCode = String(lateFailure.code || '')
            if (cfg.failoverCodes.includes(lateCode)) {
              cooldown.set(route.provider, nowMs() + Math.max(0, num(cfg.cooldownMs, 120000)))
              log(`FAIL-AFTER-CONTENT ${route.provider}/${route.model}@${effort} code=${lateCode}`)
              log(`COOLDOWN ${route.provider} ${Math.round(num(cfg.cooldownMs, 120000) / 1000)}s code=${lateCode} after=content`)
            }
          }
          yield value
          continue
        }
        if (isContentChunk(value)) {
          contentSeen = true
          for (const buffered of head) yield buffered
          head.length = 0
          yield value
          continue
        }
        const failure = failureOf(value)
        if (failure) return { failure, head, finish: value }
        head.push(value)
      }
      for (const buffered of head) yield buffered
      return { failure: undefined }
    } catch (error) {
      if (contentSeen) throw error
      return { failure: { code: String(error?.code || '') }, error }
    }
  }

  // Уровень рассуждения: ручной выбор из пикера (options.reasoningEffort) имеет
  // приоритет; если его нет — берём cfg.efforts по tier/purpose (по умолчанию low).
  // Маппинг под провайдера: official не умеет medium → low; Polza-подпровайдер
  // scx-ai-gp не объявляет max → high (иначе polza-плагин отклонит запрос).
  function effortFor(decision, options) {
    const requested = typeof options.reasoningEffort === 'string' ? options.reasoningEffort : undefined
    if (requested && ADVERTISED_EFFORTS.includes(requested)) return requested
    return cfg.efforts?.[options.purpose ? 'purpose' : decision.tier] || 'low'
  }
  function effortForRoute(route, effort) {
    if (effort === 'medium' && route.provider === 'deepseek-official') return 'low'
    if (effort === 'max' && route.provider === 'polza') return 'high'
    return effort
  }

  async function* run(options) {
    const now = new Date()
    const { decision, routes, prices } = decide(options, now)
    await ensurePolzaPin(prices.raw?.polza)
    const effort = effortFor(decision, options)
    const chain = fallbackChain(decision, routes, cfg, options)
    const state = stateFor(options)
    if (state && decision.tier) {
      // обновим tier в состоянии; usage-запись сохранит его
      state.tier = decision.tier
    }
    logDecision(decision, options, effort, `usdRub=${prices.usdRub} ${isPeak(now, prices.peakWindows) ? 'peak' : 'offpeak'}`)
    noteChosen(options, decision)

    let queue = chain
    while (queue.length > 0) {
      const route = queue[0]
      const result = yield* attempt(options, route, effort, (usage) => recordUsage(route, options, usage))
      if (!result.failure) return
      const code = String(result.failure.code || '')
      const why = result.error ? String(result.error?.code || result.error?.message || result.error).slice(0, 140) : code
      const switchable = cfg.failoverCodes.includes(code)
      const rest = switchable ? queue.slice(1) : []
      if (switchable) {
        cooldown.set(route.provider, nowMs() + Math.max(0, num(cfg.cooldownMs, 120000)))
        log(`COOLDOWN ${route.provider} ${Math.round(num(cfg.cooldownMs, 120000) / 1000)}s code=${why}`)
      }
      const next = rest[0]
      if (!next) {
        log(`FAIL ${route.provider}/${route.model}@${effortForRoute(route, effort)} code=${why} (запасного хода нет)`)
        for (const buffered of result.head || []) yield buffered
        if (result.finish) yield result.finish
        else throw result.error || new Error(code || 'llm stream failed')
        return
      }
      log(`FAILOVER ${route.provider}/${route.model}@${effortForRoute(route, effort)} -> ${next.provider}/${next.model}@${effortForRoute(next, effort)} code=${why}`)
      markCooldown(sessionKey(options), route.id, next.id)
      queue = rest
    }
  }

  const adapter = {
    providerInfo(provider) {
      return { id: provider, name: 'AutoRouter' }
    },
    providerRetryPolicy() {
      return undefined
    },
    imageRequestPricing() {
      return undefined
    },
    imageRequestTarget(_provider, _model, image) {
      return { width: image.width, height: image.height, maxBytes: image.bytes }
    },
    async listModels(provider) {
      const badge = routeBadgeFor()
      return [
        {
          provider,
          id: MODEL,
          name: MODEL_LABEL,
          ...(badge === undefined ? {} : { badge }),
          description:
            'Экономичный бюджет-маршрут под задачу: DeepSeek V4.1 Flash — Polza (самый дешёвый подпровайдер) для коротких/uncached ' +
            'или официальный DeepSeek Flash для длинных cache-heavy сессий; DeepSeek V4 Pro — для сложных задач; ' +
            'vision — Flash (official/Polza). Уровень рассуждения выбирается вручную (off/low/medium/high/max; по умолчанию low). При недоступности текущего провайдера — автоматический переход на следующего ' +
            '(failover, cooldown провайдера 120 с). Ручной выбор любого провайдера/модели в пикере сохранён.',
        },
      ]
    },
    async resolveModel(provider, model) {
      const badge = routeBadgeFor()
      return {
        provider,
        id: model,
        name: MODEL_LABEL,
        ...(badge === undefined ? {} : { badge }),
        description: 'Автоматический выбор самого дешёвого совместимого по качеству маршрута под задачу; автопереключение провайдера при сбое. Уровень рассуждения выбирается вручную (off/low/medium/high/max; по умолчанию low). Для Polza AutoRouter сам выбирает самого дешёвого совместимого подпровайдера.',
        context: { contextWindow: cfg.contextWindow },
        defaultMaxTokens: cfg.defaultMaxTokens,
        inputModalities: ['text', 'image'],
        reasoning: {
          efforts: ADVERTISED_EFFORTS.map((id) => ({ id, ...EFFORT_INFO[id] })),
          defaultEffort: 'low',
        },
      }
    },
    async prepareCall(provider, model) {
      return {
        model: await this.resolveModel(provider, model),
        stream: (options) => run(options),
      }
    },
    stream(options) {
      return run(options)
    },
  }

  ctx.llm.registerAdapter([PROVIDER], adapter)
  if (typeof ctx.inject === 'function') {
    ctx.inject(['connection'], (scope) => {
      connectionRef = scope.connection
      scope.effect?.(() => () => { connectionRef = undefined })
      const { raw } = loadPriceData(cfg)
      ensurePolzaPin(raw?.polza).catch(() => {})
    })
  }
  ctx.logger?.info?.(`dsh-autorouter: provider "${PROVIDER}" зарегистрирован, модель "${MODEL}"`)
  log(`start plugin dsh-autorouter ${VERSION} routes=${JSON.stringify(cfg.routes)}`)
}

// Для unit-тестов/диагностики: чистые функции также доступны из lib/router.js.
export { classify, hasImageInput, isPeak, priceFor, DEFAULTS as AUTOROUTER_DEFAULTS }
