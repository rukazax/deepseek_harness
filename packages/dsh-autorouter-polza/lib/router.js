/**
 * Чистая логика AutoRouter-Polz: классификация задачи, оценка объёма,
 * выбор самой бюджетной подходящей модели и самого бюджетного провайдера.
 * Не импортирует DSH — легко тестируется отдельно (см. test-router.mjs).
 */

export const REASONING_LEVELS = ['off', 'minimal', 'low', 'medium', 'high', 'xhigh', 'max']

export const DEFAULT_POOLS = {
  simple: [
    'openai/gpt-oss-20b',
    'nvidia/nemotron-3.5-lightning',
    'deepseek/deepseek-v4.1-flash-1214',
    'thinkingmachines/inkling-2-mini',
    'qwen/qwen4-35b-a3b',
    'z-ai/glm-5.3-flash',
    'openai/gpt-6-luna',
    'anthropic/claude-haiku-5.5',
  ],
  complex: [
    'deepseek/deepseek-v4.1-flash-1214',
    'qwen/qwen4-35b-a3b',
    'z-ai/glm-5.4',
    'openai/gpt-6.1-sol',
    'anthropic/claude-sonnet-5.5',
    'moonshotai/kimi-k3.1-pro',
    'google/gemini-helium',
    'openai/gpt-6-luna-pro',
  ],
  large: [
    'deepseek/deepseek-v4.1-flash-1214',
    'qwen/qwen4-35b-a3b',
    'qwen/qwen3.8-omni-flash',
    'google/gemini-helium',
    'openai/gpt-6-luna-pro',
    'qwen/qwen4-max',
    'minimax/minimax-m3.1-flash',
    'moonshotai/kimi-k3.1-pro',
  ],
}

export const TIER_ORDER = { simple: 0, complex: 1, large: 2 }

const num = (v) => {
  if (v === null || v === undefined || v === '') return null
  const n = Number(v)
  return Number.isFinite(n) ? n : null
}

const displayName = (name, id) => {
  const short = String(name || '').replace(/^[^:]{1,40}:\s*/u, '').trim()
  return short.length > 0 ? short : id
}

/** UI-уровни, которые реально перечислены в каталоге (none → off). */
export function declaredReasoningLevels(efforts, mandatory = false) {
  const values = new Set((efforts || []).map((e) => String(e).trim().toLowerCase()))
  return REASONING_LEVELS.filter((level) => level === 'off' ? (!mandatory && values.has('none')) : values.has(level))
}

function supportsReasoningParam(params) {
  const p = new Set(params || [])
  return p.has('reasoning') || p.has('reasoning_effort') || p.has('include_reasoning')
}

/** Нормализовать одну запись каталога Polza (GET /api/v1/models?include_providers=true). */
export function parseModel(raw) {
  if (!raw || raw.type !== 'chat' || typeof raw.id !== 'string') return null
  const arch = raw.architecture || {}
  const inputModalities = Array.isArray(arch.input_modalities) ? arch.input_modalities : []
  const top = raw.top_provider || {}
  const modelParams = Array.isArray(raw.supported_parameters) && raw.supported_parameters.length > 0
    ? raw.supported_parameters
    : (Array.isArray(top.supported_parameters) ? top.supported_parameters : [])
  const rootReasoning = raw.reasoning
  const topReasoning = top.reasoning
  const reasoningRaw = (topReasoning && Array.isArray(topReasoning.supported_efforts) && topReasoning.supported_efforts.length > 0)
    ? topReasoning
    : (rootReasoning && Array.isArray(rootReasoning.supported_efforts) && rootReasoning.supported_efforts.length > 0)
      ? rootReasoning
      : null
  const rawEfforts = reasoningRaw ? reasoningRaw.supported_efforts : []
  const supportsReasoning = rawEfforts.length > 0 || supportsReasoningParam(modelParams) || supportsReasoningParam(top.supported_parameters)
  const mandatory = reasoningRaw?.mandatory === true
  const declared = rawEfforts.length > 0 ? declaredReasoningLevels(rawEfforts, mandatory) : []
  const effortSet = new Set(declared.length > 0 ? declared : (supportsReasoning ? ['low', 'medium', 'high'] : []))

  const providers = []
  for (const p of Array.isArray(raw.providers) ? raw.providers : []) {
    const pricing = p?.pricing
    if (!pricing || typeof p.name !== 'string' || p.name.length === 0) continue
    const prompt = num(pricing.prompt_per_million)
    const completion = num(pricing.completion_per_million)
    if (prompt === null || completion === null || prompt <= 0 || completion <= 0) continue
    const cacheRead = num(pricing.input_cache_read_per_million)
    const overrides = Array.isArray(pricing.overrides) ? pricing.overrides.map((o) => ({
      utcDays: Array.isArray(o.utc_days) ? o.utc_days.map((d) => String(d).toLowerCase()) : null,
      utcStart: num(o.utc_start),
      utcEnd: num(o.utc_end),
      prompt: num(o.prompt_per_million),
      completion: num(o.completion_per_million),
      cacheRead: num(o.input_cache_read_per_million),
    })).filter((o) => o.prompt !== null || o.completion !== null || o.cacheRead !== null) : []
    providers.push({
      name: p.name,
      unofficial: p.is_unofficial === true,
      iconSlug: p.icon_provider_slug || raw.icon_provider_slug || null,
      contextLength: num(p.context_length) ?? num(raw.context_length),
      maxCompletionTokens: num(p.max_completion_tokens) ?? num(raw.max_completion_tokens),
      supportedParameters: Array.isArray(p.supported_parameters) && p.supported_parameters.length > 0
        ? p.supported_parameters
        : (Array.isArray(top.supported_parameters) && top.supported_parameters.length > 0 ? top.supported_parameters : modelParams),
      currency: typeof pricing.currency === 'string' ? pricing.currency.toUpperCase() : null,
      pricing: {
        prompt,
        completion,
        cacheRead: cacheRead ?? prompt,
        cacheWrite: num(pricing.input_cache_write_per_million),
        imageInput: num(pricing.image_input_per_million),
        overrides,
      },
    })
  }

  return {
    id: raw.id,
    name: raw.name || raw.id,
    displayName: displayName(raw.name, raw.id),
    vendor: raw.icon_provider_slug || String(raw.id).split('/')[0],
    iconSlug: raw.icon_provider_slug || null,
    contextLength: num(raw.context_length) || 128000,
    maxCompletionTokens: num(raw.max_completion_tokens) ?? num(top.max_completion_tokens) ?? 32768,
    inputModalities,
    supportsTools: modelParams.includes('tools') || (Array.isArray(top.supported_parameters) ? top.supported_parameters : []).includes('tools'),
    supportsReasoning,
    reasoningEfforts: [...effortSet],
    reasoningMandatory: mandatory,
    providers,
  }
}

export function parseCatalog(rawModels) {
  const models = []
  for (const raw of Array.isArray(rawModels) ? rawModels : []) {
    const m = parseModel(raw)
    if (m && m.providers.length > 0) models.push(m)
  }
  return models
}

/** Текст одного блока/сообщения. */
function blockText(part) {
  if (part == null) return ''
  if (typeof part === 'string') return part
  if (typeof part.text === 'string') return part.text
  if (typeof part.content === 'string') return part.content
  if (Array.isArray(part.content)) return part.content.map(blockText).join(' ')
  return ''
}

function messageText(message) {
  if (message == null) return ''
  if (typeof message === 'string') return message
  if (Array.isArray(message.content)) return message.content.map(blockText).join('\n')
  return blockText(message.content)
}

/** Последний пользовательский ввод: длина и маркеры сложности. */
export function analyze(messages = [], cfg = {}) {
  const users = messages.filter((m) => m && m.role === 'user')
  // приоритет — последнее сообщение живого пользователя (source.kind === 'user');
  // инструкции/системные напоминания приходят отдельными user-сообщениями и не должны
  // определять ступень задачи.
  const human = users.filter((m) => !m.source || m.source.kind === 'user' || m.source.kind === 'human')
  let last = human.length > 0 ? human[human.length - 1] : undefined
  if (last === undefined) {
    const filtered = users.filter((m) => !messageText(m).trimStart().startsWith('<system-reminder>'))
    last = filtered.length > 0 ? filtered[filtered.length - 1] : users[users.length - 1]
  }
  const text = messageText(last)
  const cut = text.search(/Current runtime context|Текущий рантайм-контекст/i)
  const prompt = cut > 0 ? text.slice(0, cut) : text
  const hay = prompt.toLowerCase()
  const markers = cfg.complexMarkers || [
    'архитектур', 'рефактор', 'почему не работает', 'отлад', 'дебаг', 'debug', 'root cause',
    'оптимизац', 'спроектир', 'миграц', 'докажи', 'выведи формулу', 'пошагово разбер', 'сложн',
    'не работает', 'исправь', 'найди причину', 'analyze', 'design', 'refactor', 'optimize', 'migrate', 'prove',
  ]
  const parallelMarkers = cfg.parallelMarkers || [
    'параллельн', 'одновременно', 'несколько задач', 'массов', 'по всем файлам', 'все файлы',
    'цикл по', 'batch', 'по каждому', 'во всех',
  ]
  return {
    chars: prompt.length,
    complex: markers.some((m) => hay.includes(m)),
    parallel: parallelMarkers.some((m) => hay.includes(m)),
    fences: (prompt.match(/```/g) || []).length,
    text: prompt,
  }
}

export function classify(messages = [], cfg = {}) {
  const a = analyze(messages, cfg)
  const cheapMax = cfg.cheapMaxChars ?? 6000
  const reasonerMax = cfg.reasonerMaxChars ?? 40000
  if (a.parallel) return { ...a, tier: 'large', reason: 'параллельная/пакетная задача' }
  if (a.chars > reasonerMax) return { ...a, tier: 'large', reason: `длина ${a.chars} > ${reasonerMax}` }
  if (a.chars >= cheapMax) return { ...a, tier: 'complex', reason: `длина ${a.chars} ≥ ${cheapMax}` }
  if (a.complex) return { ...a, tier: 'complex', reason: 'маркер сложности' }
  if (a.fences >= 3) return { ...a, tier: 'complex', reason: `блоков кода: ${a.fences}` }
  return { ...a, tier: 'simple', reason: 'короткий простой запрос' }
}

/** Есть ли картинка во входе (требуется vision-модель). */
export function hasImageInput(value, depth = 0) {
  if (value == null || depth > 8) return false
  if (Array.isArray(value)) return value.some((v) => hasImageInput(v, depth + 1))
  if (typeof value !== 'object') return false
  if (value.type === 'image' || value.type === 'image_url' || value.kind === 'image') return true
  if (typeof value.mimeType === 'string' && value.mimeType.startsWith('image/')) return true
  for (const v of Object.values(value)) if (hasImageInput(v, depth + 1)) return true
  return false
}

function countChars(value, depth = 0) {
  if (value == null || depth > 10) return 0
  if (typeof value === 'string') return value.length
  if (value instanceof Uint8Array) return 0
  if (Array.isArray(value)) {
    let n = 0
    for (const v of value) n += countChars(v, depth + 1)
    return n
  }
  if (typeof value === 'object') {
    let n = 0
    for (const [k, v] of Object.entries(value)) {
      // base64-данные картинок считаем не текстом, а приблизительно 1000 токенов на картинку
      if (typeof v === 'string' && (k === 'data' || k === 'base64') && v.length > 1024) continue
      n += countChars(v, depth + 1)
    }
    return n
  }
  return 0
}

/** Грубая оценка prompt-токенов: символы / charsPerToken (по умолчанию 3.5). */
export function estimatePromptTokens(options, cfg = {}) {
  const charsPerToken = cfg.charsPerToken ?? 3.5
  let chars = 0
  if (typeof options.system === 'string') chars += options.system.length
  chars += countChars(options.messages)
  if (Array.isArray(options.tools)) chars += countChars(options.tools)
  // одна картинка — около 1000 токенов (приблизительно)
  const imageCount = countImages(options.messages)
  return Math.max(1, Math.ceil(chars / charsPerToken) + imageCount * 1000)
}

function countImages(value, depth = 0) {
  if (value == null || depth > 8) return 0
  if (Array.isArray(value)) return value.reduce((n, v) => n + countImages(v, depth + 1), 0)
  if (typeof value !== 'object') return 0
  if (value.type === 'image' || value.type === 'image_url' || value.kind === 'image') return 1
  return Object.values(value).reduce((n, v) => n + countImages(v, depth + 1), 0)
}

function hoursMinutesToMinutes(v) {
  if (v === null || v === undefined) return null
  const n = Number(v)
  if (!Number.isFinite(n)) return null
  const hh = Math.floor(n / 100)
  const mm = n % 100
  return hh * 60 + mm
}

const DOW = ['sunday', 'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday']

/** Цена провайдера на момент now (UTC), с учётом overrides (пиковые окна). */
export function priceAt(pricing, now = new Date()) {
  let prompt = pricing.prompt
  let completion = pricing.completion
  let cacheRead = pricing.cacheRead
  const day = DOW[now.getUTCDay()]
  const minutes = now.getUTCHours() * 60 + now.getUTCMinutes()
  for (const o of pricing.overrides || []) {
    if (o.utcDays && o.utcDays.length > 0 && !o.utcDays.includes(day)) continue
    const s = hoursMinutesToMinutes(o.utcStart)
    let e = hoursMinutesToMinutes(o.utcEnd)
    if (s === null && e === null) {
      // окно не задано — считаем, что весь день
    } else {
      let start = s ?? 0
      let end = e ?? 1440
      if (end === 0 && start > 0) end = 1440
      if (!(start <= minutes && minutes < end)) continue
    }
    if (o.prompt !== null) prompt = o.prompt
    if (o.completion !== null) completion = o.completion
    if (o.cacheRead !== null) cacheRead = o.cacheRead
    break
  }
  return { prompt, completion, cacheRead: cacheRead ?? prompt }
}

/** Поддерживает ли модель/провайдер выбранный UI-уровень рассуждений. */
export function modelSupportsEffort(model, effort) {
  if (!effort) return true
  if (!model.supportsReasoning) return false
  return model.reasoningEfforts.includes(effort)
}

function providerSupportsTools(provider, model, needTools) {
  if (!needTools) return true
  const params = provider.supportedParameters && provider.supportedParameters.length > 0
    ? provider.supportedParameters
    : null
  if (params) return params.includes('tools')
  return model.supportsTools
}

function providerSupportsImage(provider, model, needImage) {
  if (!needImage) return true
  return model.inputModalities.includes('image')
}

/**
 * Выбрать маршрут: самая бюджетная подходящая модель + самый бюджетный
 * официальный провайдер. previous — прошлый выбор сессии для сохранения кэша.
 *
 * @param {object} input {catalog, options, cfg, previous, cacheShare, now}
 * @returns {null|object}
 */
export function chooseRoute({ catalog, options, cfg = {}, previous = null, cacheShare = 0, now = new Date(), promptTokensOverride = null, excludeProviders = null, excludeModels = null }) {
  if (!Array.isArray(catalog) || catalog.length === 0) return null
  const byId = new Map(catalog.map((m) => [m.id, m]))
  const tierInfo = classify(options.messages, cfg)
  const tier = tierInfo.tier
  const effort = options.reasoningEffort
  const needTools = Array.isArray(options.tools) && options.tools.length > 0
  const needImage = hasImageInput(options.messages)
  const promptTokens = Math.max(1, Math.round(promptTokensOverride ?? estimatePromptTokens(options, cfg)))
  const defaultOut = cfg.defaultOutputTokens ?? 1024
  const poolConfig = cfg.pools || DEFAULT_POOLS
  const tierPool = Array.isArray(poolConfig[tier]) ? poolConfig[tier].filter((id) => byId.has(id)) : []
  const tierPoolIds = new Set(tierPool.length > 0 ? tierPool : catalog.map((m) => m.id))

  const excluded = excludeProviders instanceof Set ? excludeProviders : new Set(excludeProviders || [])
  const excludedModels = excludeModels instanceof Set ? excludeModels : new Set(excludeModels || [])
  function evaluateProvider(model, provider, share = 0) {
    if (!provider) return null
    if (excludedModels.has(model.id)) return null
    if (excluded.has(provider.name)) return null
    if (!cfg.allowUnofficialProviders && provider.unofficial) return null
    // Все цены Polza сейчас в RUB; провайдера с другой валютой сравнивать нельзя.
    // Старый кэш каталога может не содержать поле currency — это не повод отбрасывать.
    if (typeof provider.currency === 'string' && provider.currency !== 'RUB') return null
    if (!providerSupportsTools(provider, model, needTools)) return null
    if (!providerSupportsImage(provider, model, needImage)) return null
    if (!modelSupportsEffort(model, effort)) return null
    const ctxWindow = provider.contextLength ?? model.contextLength
    const maxOut = provider.maxCompletionTokens ?? model.maxCompletionTokens ?? 32768
    const completionTokens = Math.max(1, Math.min(defaultOut, maxOut))
    // резерв под ответ: не больше 15% окна и не больше запрошенного/модельного max_tokens;
    // фактический max_tokens адаптер затем ужмёт под остаток контекста
    const reservedOut = Math.max(1024, Math.min(options.maxTokens ?? completionTokens, maxOut, Math.floor(ctxWindow * 0.15)))
    if (promptTokens + reservedOut > ctxWindow) return null
    const price = priceAt(provider.pricing, now)
    const cachedTokens = Math.round(promptTokens * Math.max(0, Math.min(1, share)))
    const nonCached = promptTokens - cachedTokens
    const cost = (nonCached * price.prompt + cachedTokens * price.cacheRead + completionTokens * price.completion) / 1e6
    return {
      model,
      provider,
      price,
      cost,
      promptTokens,
      completionTokens,
      cachedTokens,
      ctxWindow,
      maxOut,
      tier,
      tierInfo,
      needTools,
      needImage,
      effort,
      cacheShare: share,
    }
  }

  function evaluate(model, share = 0) {
    let best = null
    for (const provider of model.providers) {
      const ev = evaluateProvider(model, provider, share)
      if (ev === null) continue
      if (best === null || ev.cost < best.cost ||
          (ev.cost === best.cost && ev.price.prompt < best.price.prompt) ||
          (ev.cost === best.cost && ev.price.prompt === best.price.prompt && ev.provider.name < best.provider.name)) best = ev
    }
    return best
  }

  function eligibleForTier(model, tierKey) {
    const pool = Array.isArray(poolConfig[tierKey]) ? poolConfig[tierKey] : []
    if (pool.length === 0) return true
    return pool.includes(model.id)
  }

  function keepPrevious() {
    if (!previous || !previous.modelId) return null
    if (options.purpose) return null
    const model = byId.get(previous.modelId)
    if (!model) return null
    if (excludedModels.has(model.id)) return null
    // эскалация ступени: прошлая модель сохраняется, только если она в пуле новой ступени
    if (TIER_ORDER[tier] > (TIER_ORDER[previous.tier] ?? 0) && !eligibleForTier(model, tier)) return null
    const provider = model.providers.find((p) => p.name === previous.provider)
    if (!provider) return null
    // важно: для кэша сохраняем именно прошлого провайдера, а не пересчитываем самого дешёвого
    return evaluateProvider(model, provider, cacheShare)
  }

  let kept = false
  let decision = null
  const prev = keepPrevious()
  if (prev) {
    decision = prev
    kept = true
  } else {
    let best = null
    for (const model of catalog) {
      if (!tierPoolIds.has(model.id)) continue
      const ev = evaluate(model, 0)
      if (!ev) continue
      if (best === null || ev.cost < best.cost || (ev.cost === best.cost && ev.model.displayName < best.model.displayName)) best = ev
    }
    if (!best && tierPool.length > 0) {
      // пул не дал подходящих — fallback на весь каталог
      for (const model of catalog) {
        const ev = evaluate(model, 0)
        if (!ev) continue
        if (best === null || ev.cost < best.cost || (ev.cost === best.cost && ev.model.displayName < best.model.displayName)) best = ev
      }
    }
    decision = best
  }
  if (!decision) return null
  decision.kept = kept
  decision.tier = decision.tier || tier
  decision.tierInfo = decision.tierInfo || tierInfo
  // какие ещё кандидаты были (для лога)
  decision.candidateCount = tierPoolIds.size
  return decision
}

/**
 * Классификация ошибки провайдера до первого содержательного чанка.
 * Чистая функция — используется адаптером и покрывается тестами.
 * action: 'abort' | 'fail-fast' | 'retry'; cooldown — ставить ли провайдеру паузу.
 */
export function classifyProviderFailure({ code = '', message = '', signalAborted = false } = {}) {
  if (signalAborted || code === 'ABORTED') return { action: 'abort', cooldown: false, toolsLimit: false }
  if (['MISSING_CREDENTIAL', 'INVALID_CREDENTIAL', 'AUTH', 'INVALID_CONFIG', 'UNKNOWN_MODEL', 'NO_ADAPTER'].includes(code)) {
    return { action: 'fail-fast', cooldown: false, toolsLimit: false }
  }
  if (code === 'CONTEXT_WINDOW_EXCEEDED') return { action: 'retry', cooldown: false, toolsLimit: false }
  return { action: 'retry', cooldown: true, toolsLimit: /at most \d+ tools|tools are allowed|too many tools/i.test(message) }
}
