/**
 * Чистая логика экономичного AutoRouter (без импорта DSH — тестируется отдельно).
 *
 * Идея: под задачу выбирается не «самая дешёвая модель вообще», а самый дешёвый
 * маршрут среди совместимых по качеству:
 *   simple / complex → DeepSeek V4.1 Flash: Polza `relace/prime` (дёшево на uncached)
 *                      или официальный DeepSeek Flash (дёшево на cache-read);
 *   large            → тот же Flash, но с большим горизонтом: на длинной сессии
 *                      официальный cache-hit обычно выигрывает;
 *   hard             → DeepSeek V4 Pro (официальный), только когда задача действительно тяжёлая;
 *   image            → официальный DeepSeek Flash (vision).
 *
 * Кэш сохраняется sticky-маршрутом сессии: при повторных запросах учитывается
 * прошлый prompt как закэшированный префикс; переключение на другого провайдера
 * возможно только если выигрыш перекрывает потерю кэша (switchMargin).
 */

export const DEFAULTS = {
  cheapMaxChars: 6000,
  largeMinChars: 30000,
  hardMinChars: 60000,
  charsPerToken: 3.5,
  steadyCacheShare: 0.985,
  cachePrefixFactor: 0.98,
  switchMargin: 0.15,
  futureCalls: { simple: 1, complex: 3, large: 10, hard: 3 },
  outputTokens: { simple: 600, complex: 1200, large: 2000, hard: 2500 },
  efforts: { simple: 'medium', complex: 'medium', large: 'medium', hard: 'medium', purpose: 'medium' },
  pools: {
    simple: ['flash-polza', 'flash-official'],
    complex: ['flash-polza', 'flash-official'],
    large: ['flash-polza', 'flash-official'],
    hard: ['pro-official'],
  },
  hardMarkers: [
    'докажи', 'выведи формулу', 'формальное доказательств', 'глубокое исследование',
    'глубокий анализ', 'root cause', 'математическ', 'hard problem', 'deep dive',
    'formal proof', 'exhaustive', 'исследуй', 'сравнительный анализ', 'очень сложн',
  ],
  complexMarkers: [
    'архитектур', 'рефактор', 'почему не работает', 'отлад', 'дебаг', 'debug',
    'оптимизац', 'спроектир', 'миграц', 'пошагово разбер', 'сложн', 'не работает',
    'исправь', 'найди причину', 'analyze', 'design', 'refactor', 'optimize',
    'migrate', 'prove', 'сравни', 'аудит', 'расследуй',
  ],
  parallelMarkers: [
    'параллельн', 'одновременно', 'несколько задач', 'массов', 'по всем файлам',
    'все файлы', 'цикл по', 'batch', 'по каждому', 'во всех',
  ],
}

export function blockText(part) {
  if (part == null) return ''
  if (typeof part === 'string') return part
  if (typeof part.text === 'string') return part.text
  if (typeof part.content === 'string') return part.content
  if (Array.isArray(part.content)) return part.content.map(blockText).join(' ')
  return ''
}

export function messageText(message) {
  if (message == null) return ''
  if (typeof message === 'string') return message
  if (Array.isArray(message.content)) return message.content.map(blockText).join('\n')
  return blockText(message.content)
}

/** Последний живой пользовательский ввод (без служебного рантайм-контекста). */
export function analyze(messages = [], cfg = {}) {
  const users = messages.filter((m) => m && m.role === 'user')
  const human = users.filter((m) => !m.source || m.source.kind === 'user' || m.source.kind === 'human')
  let last = human.length > 0 ? human[human.length - 1] : undefined
  if (last === undefined) {
    const filtered = users.filter((m) => !messageText(m).trimStart().startsWith('<system-reminder>'))
    last = filtered.length > 0 ? filtered[filtered.length - 1] : users[users.length - 1]
  }
  const raw = messageText(last)
  const cut = raw.search(/Current runtime context|Текущий рантайм-контекст/i)
  const prompt = cut > 0 ? raw.slice(0, cut) : raw
  const hay = prompt.toLowerCase()
  const markers = (list) => list.some((m) => hay.includes(String(m).toLowerCase()))
  const c = { ...DEFAULTS, ...cfg }
  return {
    chars: prompt.length,
    complex: markers(c.complexMarkers || DEFAULTS.complexMarkers),
    hard: markers(c.hardMarkers || DEFAULTS.hardMarkers),
    parallel: markers(c.parallelMarkers || DEFAULTS.parallelMarkers),
    fences: (prompt.match(/```/g) || []).length,
    text: prompt,
  }
}

/** Ступень задачи: simple / complex / large / hard. */
export function classify(messages = [], cfg = {}) {
  const c = { ...DEFAULTS, ...cfg }
  const a = analyze(messages, c)
  if (a.hard || a.chars > (c.hardMinChars ?? DEFAULTS.hardMinChars)) {
    return { ...a, tier: 'hard', reason: a.hard ? 'маркер сложной задачи' : `длина ${a.chars} > ${c.hardMinChars}` }
  }
  if (a.parallel) return { ...a, tier: 'large', reason: 'параллельная/пакетная задача' }
  if (a.chars > (c.largeMinChars ?? DEFAULTS.largeMinChars)) return { ...a, tier: 'large', reason: `длина ${a.chars} > ${c.largeMinChars}` }
  if (a.chars >= (c.cheapMaxChars ?? DEFAULTS.cheapMaxChars)) return { ...a, tier: 'complex', reason: `длина ${a.chars} ≥ ${c.cheapMaxChars}` }
  if (a.complex) return { ...a, tier: 'complex', reason: 'маркер сложности' }
  if (a.fences >= 3) return { ...a, tier: 'complex', reason: `блоков кода: ${a.fences}` }
  return { ...a, tier: 'simple', reason: 'короткий простой запрос' }
}

export function hasImageInput(value, depth = 0) {
  if (value == null || depth > 8) return false
  if (Array.isArray(value)) return value.some((v) => hasImageInput(v, depth + 1))
  if (typeof value !== 'object') return false
  if (value.type === 'image' || value.type === 'image_url' || value.kind === 'image') return true
  if (typeof value.mimeType === 'string' && value.mimeType.startsWith('image/')) return true
  for (const v of Object.values(value)) if (hasImageInput(v, depth + 1)) return true
  return false
}

export function countImages(value, depth = 0) {
  if (value == null || depth > 8) return 0
  if (Array.isArray(value)) return value.reduce((n, v) => n + countImages(v, depth + 1), 0)
  if (typeof value !== 'object') return 0
  if (value.type === 'image' || value.type === 'image_url' || value.kind === 'image') return 1
  return Object.values(value).reduce((n, v) => n + countImages(v, depth + 1), 0)
}

export function countChars(value, depth = 0) {
  if (value == null || depth > 10) return 0
  if (typeof value === 'string') return value.length
  if (value instanceof Uint8Array) return 0
  if (Array.isArray(value)) return value.reduce((n, v) => n + countChars(v, depth + 1), 0)
  if (typeof value === 'object') {
    let n = 0
    for (const [k, v] of Object.entries(value)) {
      if (typeof v === 'string' && (k === 'data' || k === 'base64') && v.length > 1024) continue
      n += countChars(v, depth + 1)
    }
    return n
  }
  return 0
}

/** Грубая оценка prompt-токенов: system + messages + tools, символы/charsPerToken + 1000 на картинку. */
export function estimatePromptTokens(options, cfg = {}) {
  const c = { ...DEFAULTS, ...cfg }
  let chars = 0
  if (typeof options.system === 'string') chars += options.system.length
  chars += countChars(options.messages)
  if (Array.isArray(options.tools)) chars += countChars(options.tools)
  const images = countImages(options.messages)
  return Math.max(1, Math.ceil(chars / (c.charsPerToken ?? DEFAULTS.charsPerToken)) + images * 1000)
}

const DOW = ['sunday', 'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday']

export function isPeak(now = new Date(), windows = [[1, 4], [6, 10]]) {
  const day = now.getUTCDay()
  if (day === 0 || day === 6) return false
  const hours = now.getUTCHours() + now.getUTCMinutes() / 60
  return (windows || []).some(([a, b]) => hours >= a && hours < b)
}

/** Цена маршрута в RUB за 1M токенов на момент now. */
export function priceFor(route, now = new Date(), peakWindows = [[1, 4], [6, 10]]) {
  const base = route.pricing
  if (!base) throw new Error(`autorouter: нет pricing у ${route.id}`)
  if (route.peakPricing && isPeak(now, peakWindows)) return route.peakPricing
  return base
}

/**
 * Выбрать маршрут.
 * @param {object} input {routes, options, cfg, state, now, peakWindows}
 * @returns {object} решение с оценкой стоимости и кандидатами
 */
export function chooseRoute({ routes, options, cfg = {}, state = null, now = new Date(), peakWindows = [[1, 4], [6, 10]] }) {
  if (!Array.isArray(routes) || routes.length === 0) throw new Error('autorouter: пустой список маршрутов')
  const c = { ...DEFAULTS, ...cfg }
  const byId = new Map(routes.map((r) => [r.id, r]))
  const tierInfo = options.purpose
    ? { tier: 'simple', reason: `служебный запрос (${options.purpose})`, chars: 0, complex: false, hard: false, parallel: false, fences: 0 }
    : classify(options.messages, c)
  const needImage = hasImageInput(options.messages)
  const promptTokens = Math.max(1, Math.round(estimatePromptTokens(options, c)))
  let tier = tierInfo.tier
  if (needImage) tier = 'simple' // vision есть только у Flash; V4 Pro картинки не поддерживает
  const pool = c.pools?.[tier] || DEFAULTS.pools[tier] || []
  let ids = pool.filter((id) => byId.has(id))
  if (needImage) ids = ids.filter((id) => byId.get(id).vision)
  if (ids.length === 0) ids = routes.filter((r) => !needImage || r.vision).map((r) => r.id)
  if (ids.length === 0) throw new Error(`autorouter: нет маршрутов для tier=${tier} image=${needImage}`)

  const outputTokens = c.outputTokens?.[tier] ?? DEFAULTS.outputTokens[tier] ?? 1000
  const futureCalls = options.purpose ? 0 : (c.futureCalls?.[tier] ?? DEFAULTS.futureCalls[tier] ?? 1)
  const currentId = state && state.routeId

  const evalRoute = (r) => {
    const pricing = priceFor(r, now, peakWindows)
    const prev = state && state.routeId === r.id ? Number(state.lastPromptTokens || 0) : 0
    const cachedNow = Math.max(0, Math.min(promptTokens, Math.round(prev * (c.cachePrefixFactor ?? 0.98))))
    const costNow = ((promptTokens - cachedNow) * pricing.prompt + cachedNow * pricing.cacheRead + outputTokens * pricing.completion) / 1e6
    const steadyCached = Math.round(promptTokens * (c.steadyCacheShare ?? 0.97))
    const futureCost = ((promptTokens - steadyCached) * pricing.prompt + steadyCached * pricing.cacheRead + outputTokens * pricing.completion) / 1e6
    const projected = costNow + futureCalls * futureCost
    return { route: r, pricing, promptTokens, outputTokens, cachedNow, costNow, futureCost, futureCalls, projected, current: currentId === r.id }
  }

  const candidates = ids.map((id) => evalRoute(byId.get(id))).sort((a, b) => a.projected - b.projected)
  let chosen = candidates[0]
  let kept = false
  const currentCand = candidates.find((x) => x.current)
  if (currentCand && currentCand.route.id !== chosen.route.id) {
    // Сохраняем кэш: меняем провайдера только при существенном выигрыше.
    if (chosen.projected >= currentCand.projected * (1 - (c.switchMargin ?? 0.15))) {
      chosen = currentCand
      kept = true
    }
  } else if (currentCand) {
    kept = true
  }
  return {
    tier,
    tierInfo,
    needImage,
    promptTokens,
    outputTokens,
    futureCalls,
    chosen: chosen.route,
    kept,
    costNow: chosen.costNow,
    projected: chosen.projected,
    candidates: candidates.map((x) => ({ id: x.route.id, costNow: x.costNow, projected: x.projected, current: x.current, cachedNow: x.cachedNow })),
    stateBefore: state,
  }
}

/** Резервная цепочка: выбранный маршрут, затем совместимые альтернативы. */
export function fallbackChain(decision, routes, cfg = {}, options = {}) {
  const c = { ...DEFAULTS, ...cfg }
  const byId = new Map(routes.map((r) => [r.id, r]))
  const needImage = !!decision.needImage
  const primary = byId.get(decision.chosen.id) || decision.chosen
  const out = [primary]
  const add = (route) => {
    if (!route || out.some((x) => x.id === route.id)) return
    if (needImage && !route.vision) return
    out.push(route)
  }
  if (primary.quality === 'pro') {
    add(byId.get('flash-official'))
    add(byId.get('flash-polza'))
  } else {
    const otherId = primary.id === 'flash-official' ? 'flash-polza' : 'flash-official'
    add(byId.get(otherId))
  }
  // Если пользователь явно запретил провайдера в options (не используется) — не ломаем.
  return out
}

/** Оценка стоимости одного запроса (для журнала/тестов). */
export function snapshotCost(route, promptTokens, outputTokens, now, peakWindows) {
  const p = priceFor(route, now, peakWindows)
  return ((promptTokens * p.prompt + outputTokens * p.completion) / 1e6)
}
