/**
 * dsh-autorouter-polza — провайдер `autorouter-polza` для DeepSeek Harness.
 *
 * AutoRouter-Polz: автоматически выбирает самую бюджетную подходящую модель
 * каталога Polza.ai и самого бюджетного официального провайдера для неё,
 * с сохранением кэша промптов (sticky-маршрут в пределах сессии).
 *
 * Ядро DSH не патчится. Настройки — в cordis.patch.yml профиля (строка
 * `autorouter-polza`): пулы моделей по ступеням, TTL каталога, лог.
 */
import { AsyncLocalStorage } from 'node:async_hooks'
import { appendFileSync, existsSync, mkdirSync, readFileSync, renameSync, statSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { homedir } from 'node:os'
import z from '@deepseek-ai/schemastery'
import { PiAiAdapter } from '@deepseek-ai/dsh-llm-pi-ai'
import { openAICompletionsApi } from '@earendil-works/pi-ai/api/openai-completions.lazy'
import { credentialRef } from '@deepseek-ai/dsh-credentials'
import { launchEnvironmentOf } from '@deepseek-ai/dsh-launch-environment'
import { LlmError, resolveImageAttachmentAccess } from '@deepseek-ai/dsh-llm'
import { DEFAULT_POOLS, REASONING_LEVELS, chooseRoute, classifyProviderFailure, estimatePromptTokens, parseCatalog } from './lib/router.js'
import { rewriteReplayMessages } from './lib/replay.js'

export const name = 'dsh-autorouter-polza'
export const inject = ['llm']

const PROVIDER = 'autorouter-polza'
const MODEL = 'auto'
const TITLE = 'AutoRouter-Polz'
const LOG_MAX_BYTES = 2 * 1024 * 1024
const FALLBACK_CONTEXT = 1_048_576
const FALLBACK_MAX_TOKENS = 32_768

export const Config = z.object({
  baseURL: z.string().default('https://polza.ai/api').description('Корень API Polza.ai (инференс: {baseURL}/v1).'),
  apiKeyEnv: z.string().default('POLZA_API_KEY').volatile().description('Имя учётной записи с ключом pza_… (как у плагина Пользы).'),
  catalogTtlHours: z.number().default(6).description('Как часто перечитывать каталог моделей и цен.'),
  log: z.string().default('/var/log/dsh-autorouter-polza.log').description('Файл журнала решений роутера.'),
  cheapMaxChars: z.number().default(6000).description('С этой длины запрос считается сложным (ступень complex).'),
  reasonerMaxChars: z.number().default(40000).description('С этой длины запрос считается большим (ступень large).'),
  allowUnofficialProviders: z.boolean().default(false).description('Разрешать неофициальных провайдеров Polza (по умолчанию нет).'),
  defaultOutputTokens: z.number().default(1024).description('Оценка выходных токенов для сравнения цен.'),
  charsPerToken: z.number().default(3.0).description('Грубая оценка токенов до первого фактического usage.'),
  simpleModels: z.array(z.string()).default([...DEFAULT_POOLS.simple]).volatile().description('Пул моделей для простых задач.'),
  complexModels: z.array(z.string()).default([...DEFAULT_POOLS.complex]).volatile().description('Пул моделей для сложных задач.'),
  largeModels: z.array(z.string()).default([...DEFAULT_POOLS.large]).volatile().description('Пул моделей для больших/длинных задач.'),
})

function dshHome() {
  return process.env['DSH_HOME'] ?? join(homedir(), '.dsh')
}

function trimSlash(u) {
  return String(u).replace(/\/+$/u, '')
}

function logRotate(path) {
  try {
    if (existsSync(path) && statSync(path).size > LOG_MAX_BYTES) renameSync(path, `${path}.1`)
  } catch {}
}

function displayName(rawName, id) {
  const short = String(rawName || '').replace(/^[^:]{1,40}:\s*/u, '').trim()
  return short.length > 0 ? short : id
}

function polzaCompat(modelId) {
  return {
    supportsStore: false,
    supportsDeveloperRole: false,
    supportsReasoningEffort: true,
    supportsUsageInStreaming: true,
    maxTokensField: 'max_tokens',
    thinkingFormat: 'openrouter',
    ...(modelId.startsWith('anthropic/') ? { cacheControlFormat: 'anthropic' } : {}),
  }
}

function thinkingLevelMap(efforts) {
  if (!Array.isArray(efforts) || efforts.length === 0) return undefined
  const map = {}
  for (const level of REASONING_LEVELS) map[level] = efforts.includes(level) ? (level === 'off' ? 'none' : level) : null
  return map
}

/** Ключ отдаёт сам DSH (credential ref), pi-ai только передаёт его как Bearer. */
function harnessApiKeyAuth() {
  return {
    apiKey: {
      name: 'Polza',
      resolve: ({ credential }) => Promise.resolve({
        auth: credential?.key === undefined ? {} : { apiKey: credential.key },
        source: 'Polza',
      }),
    },
  }
}

const pinContext = new AsyncLocalStorage()

export function apply(ctx, config) {
  const baseUrl = trimSlash(config.baseURL)
  const inferenceUrl = `${baseUrl}/v1`
  const keyName = () => config.apiKeyEnv.get()
  const keyRef = () => credentialRef(keyName())
  const logPath = () => config.log
  const routerCfg = () => ({
    cheapMaxChars: config.cheapMaxChars,
    reasonerMaxChars: config.reasonerMaxChars,
    allowUnofficialProviders: config.allowUnofficialProviders,
    defaultOutputTokens: config.defaultOutputTokens,
    charsPerToken: config.charsPerToken,
    pools: {
      simple: config.simpleModels.get(),
      complex: config.complexModels.get(),
      large: config.largeModels.get(),
    },
  })

  const log = (line) => {
    try {
      const path = logPath()
      mkdirSync(dirname(path), { recursive: true })
      logRotate(path)
      appendFileSync(path, `${new Date().toISOString()} ${line}\n`)
    } catch {}
  }

  const services = {}
  for (const service of ['credentials', 'attachments', 'fs']) {
    ctx.inject([service], (child) => {
      child.effect(() => {
        services[service] = child.get(service)
        return () => { delete services[service] }
      })
    })
  }

  const currentKey = async () => {
    const ref = keyRef()
    const credentials = services.credentials
    const hit = credentials !== undefined ? (await credentials.resolve(ref))?.value : launchEnvironmentOf(ctx).get(ref)?.value
    if (hit === undefined || hit.length === 0) return undefined
    return hit.trim()
  }

  const resolveApiKey = async () => {
    const key = await currentKey()
    if (key === undefined) {
      throw new LlmError(`AutoRouter-Polz: нет ключа Пользы ${keyName()} (вход в Настройки → Польза или /polza key pza_…)`,
        'MISSING_CREDENTIAL')
    }
    return key
  }

  // ---------- каталог Polza (модели + провайдеры + цены) ----------
  const cachePath = join(dshHome(), 'autorouter-polza', 'catalog.json')
  let catalog = []
  let catalogById = new Map()
  let catalogFetchedAt = 0
  let catalogLoading = null
  let profileEpoch = 0

  try {
    const cached = JSON.parse(readFileSync(cachePath, 'utf8'))
    if (cached && cached.baseUrl === baseUrl && Array.isArray(cached.models) && cached.models.length > 0) {
      catalog = cached.models
      catalogById = new Map(catalog.map((m) => [m.id, m]))
      catalogFetchedAt = Date.parse(cached.fetchedAt) || 0
    }
  } catch {}

  const saveCatalogCache = (models) => {
    try {
      mkdirSync(dirname(cachePath), { recursive: true })
      writeFileSync(cachePath, JSON.stringify({
        baseUrl,
        fetchedAt: new Date().toISOString(),
        models,
      }))
    } catch {}
  }

  const fetchCatalog = async () => {
    const key = await resolveApiKey()
    const response = await fetch(`${baseUrl}/v1/models?include_providers=true`, {
      headers: { Authorization: `Bearer ${key}`, Accept: 'application/json' },
      signal: AbortSignal.timeout(45000),
    })
    if (!response.ok) throw new LlmError(`AutoRouter-Polz: каталог Polza ответил HTTP ${response.status}`, 'SERVER')
    const json = await response.json()
    const raw = Array.isArray(json) ? json : (json.data ?? json.models ?? [])
    const parsed = parseCatalog(raw)
    if (parsed.length === 0) throw new LlmError('AutoRouter-Polz: каталог Polza пуст', 'SERVER')
    return parsed
  }

  const refreshCatalog = (force = false) => {
    const ttlMs = Math.max(0.25, config.catalogTtlHours) * 3_600_000
    if (!force && catalog.length > 0 && Date.now() - catalogFetchedAt < ttlMs) return Promise.resolve(catalog)
    if (catalogLoading !== null) return catalogLoading
    catalogLoading = fetchCatalog()
      .then((models) => {
        catalog = models
        catalogById = new Map(models.map((m) => [m.id, m]))
        catalogFetchedAt = Date.now()
        profileEpoch++
        saveCatalogCache(models)
        log(`CATALOG ok models=${models.length} providers=${models.reduce((n, m) => n + m.providers.length, 0)}`)
        return models
      })
      .catch((error) => {
        log(`CATALOG fail: ${error instanceof Error ? error.message : String(error)}`)
        if (catalog.length === 0) throw error
        return catalog
      })
      .finally(() => { catalogLoading = null })
    return catalogLoading
  }

  const ensureCatalog = async () => {
    if (catalog.length === 0) await refreshCatalog(true)
    else if (Date.now() - catalogFetchedAt > Math.max(0.25, config.catalogTtlHours) * 3_600_000) {
      refreshCatalog(false).catch(() => {})
    }
    if (catalog.length === 0) throw new LlmError('AutoRouter-Polz: каталог Polza недоступен', 'SERVER')
    return catalog
  }

  // ---------- состояние маршрутизации ----------
  const statePath = join(dshHome(), 'autorouter-polza', 'state.json')
  const sessions = new Map()
  let lastRoute = {
    modelId: null,
    displayName: 'авто',
    providerName: null,
    iconSlug: null,
    tier: null,
    cost: null,
    updatedAt: null,
  }
  try {
    const saved = JSON.parse(readFileSync(statePath, 'utf8'))
    const now = Date.now()
    for (const [id, st] of Object.entries(saved?.sessions || {})) {
      if (!st || typeof st !== 'object') continue
      if (typeof st.updatedAt === 'number' && now - st.updatedAt > 14 * 24 * 3600_000) continue
      if (typeof st.modelId === 'string' && typeof st.provider === 'string') sessions.set(id, st)
    }
    if (saved?.lastRoute && typeof saved.lastRoute === 'object') lastRoute = { ...lastRoute, ...saved.lastRoute }
    if (sessions.size > 500) {
      const sorted = [...sessions.entries()].sort((a, b) => (b[1].updatedAt || 0) - (a[1].updatedAt || 0))
      sessions.clear()
      for (const [id, st] of sorted.slice(0, 500)) sessions.set(id, st)
    }
  } catch {}
  const saveState = () => {
    try {
      mkdirSync(dirname(statePath), { recursive: true })
      writeFileSync(statePath, JSON.stringify({
        baseUrl,
        savedAt: new Date().toISOString(),
        lastRoute,
        sessions: Object.fromEntries(sessions),
      }))
    } catch {}
  }

  const emitModelsUpdated = () => {
    try { ctx.emit('llm/models-updated', PROVIDER) } catch {}
  }

  const applyDecision = (decision, options) => {
    const purpose = options.purpose
    if (purpose) return // служебные (заголовок/компакция) не меняют отображение и sticky-маршрут
    const sessionId = options.sessionId === undefined ? '__default__' : String(options.sessionId)
    const previous = sessions.get(sessionId)
    sessions.set(sessionId, {
      modelId: decision.model.id,
      provider: decision.provider.name,
      tier: decision.tier,
      lastChars: decision.requestChars ?? null,
      lastPromptTokens: decision.promptTokens,
      lastInputTotal: decision.lastInputTotal ?? null,
      lastCacheReadTokens: decision.lastCacheReadTokens ?? null,
      updatedAt: Date.now(),
    })
    const nextDisplay = decision.model.displayName
    const nextIcon = decision.model.iconSlug || decision.provider.iconSlug || null
    const changed = lastRoute.modelId !== decision.model.id ||
      lastRoute.displayName !== nextDisplay ||
      lastRoute.providerName !== decision.provider.name ||
      lastRoute.iconSlug !== nextIcon
    lastRoute = {
      modelId: decision.model.id,
      displayName: nextDisplay,
      providerName: decision.provider.name,
      iconSlug: nextIcon,
      tier: decision.tier,
      cost: decision.cost,
      updatedAt: Date.now(),
    }
    saveState()
    log(`ROUTE ${decision.tier} ${decision.model.id}@${decision.provider.name} cost≈${decision.cost.toFixed(5)}₽ ` +
      `tok=${decision.promptTokens}/cached=${decision.cachedTokens} cache=${(decision.cacheShare * 100).toFixed(0)}% ` +
      `kept=${decision.kept}${previous ? '' : ' new-session'}${changed ? ' display' : ''}`)
    if (changed) emitModelsUpdated()
  }

  const chooseFor = async (options, control = {}) => {
    await ensureCatalog()
    const cfg = routerCfg()
    const sessionId = options.sessionId === undefined ? null : String(options.sessionId)
    const purpose = options.purpose
    const prevState = sessionId !== null && !purpose ? sessions.get(sessionId) : null
    let promptTokens
    const estimated = estimatePromptTokens(options, cfg)
    let requestChars = 0
    try {
      const charsCfg = { ...cfg, charsPerToken: 1 }
      requestChars = estimatePromptTokens(options, charsCfg)
    } catch {}
    if (prevState && prevState.lastChars && prevState.lastPromptTokens) {
      const scale = Math.max(0.5, Math.min(2.0, requestChars / prevState.lastChars)) * 1.05
      promptTokens = Math.max(1, Math.round(prevState.lastPromptTokens * scale))
    } else {
      // первая оценка по символам: запас 8% на различие токенизаторов
      promptTokens = Math.max(1, Math.round(estimated * 1.08))
    }
    const cacheShare = prevState && prevState.lastInputTotal
      ? Math.min(0.999, Math.max(0, (prevState.lastCacheReadTokens || 0) / Math.max(1, promptTokens)))
      : 0
    const previous = prevState ? {
      modelId: prevState.modelId,
      provider: prevState.provider,
      tier: prevState.tier,
    } : null
    const decision = chooseRoute({
      catalog,
      options,
      cfg,
      previous: (purpose || control.forceReroute) ? null : previous,
      cacheShare: (purpose || control.forceReroute) ? 0 : cacheShare,
      promptTokensOverride: promptTokens,
      excludeProviders: control.excludeProviders ?? null,
      excludeModels: control.excludeModels ?? null,
    })
    if (!decision) throw new LlmError('AutoRouter-Polz: не найдено подходящей модели (проверьте pools и каталог Polza)', 'NO_MODEL')
    decision.requestChars = requestChars
    return decision
  }

  const recordUsage = (decision, options, usage) => {
    if (!usage || options.purpose) return
    const sessionId = options.sessionId === undefined ? '__default__' : String(options.sessionId)
    const state = sessions.get(sessionId)
    if (!state) return
    const totalPrompt = (usage.inputTokens || 0) + (usage.cacheReadTokens || 0) + (usage.cacheWriteTokens || 0)
    if (totalPrompt > 0) {
      state.lastInputTotal = totalPrompt
      state.lastPromptTokens = totalPrompt
      state.lastCacheReadTokens = usage.cacheReadTokens || 0
      state.lastChars = decision.requestChars ?? state.lastChars
      saveState()
    }
  }

  // ---------- pi-ai профиль ----------
  function withProvider(piModel, options) {
    const pin = pinContext.getStore()
    const forceProvider = pin && pin.modelId === piModel.id ? pin.provider : undefined
    const maxTokens = Number.isFinite(piModel.maxTokens) ? piModel.maxTokens : undefined
    return {
      ...(options || {}),
      onPayload: async (payload, model) => {
        const base = options?.onPayload ? await options.onPayload(payload, model) : payload
        const body = { ...(base ?? payload) }
        if (maxTokens !== undefined && typeof body.max_tokens === 'number' && body.max_tokens > maxTokens) body.max_tokens = maxTokens
        if (forceProvider) body.provider = { only: [forceProvider], order: [forceProvider], allow_fallbacks: true }
        return body
      },
    }
  }

  function toPiModel(m) {
    const levels = thinkingLevelMap(m.reasoningEfforts)
    const contextWindow = m.contextLength || 128_000
    const maxTokens = Math.min(m.maxCompletionTokens || FALLBACK_MAX_TOKENS, contextWindow)
    return {
      id: m.id,
      name: m.displayName,
      api: 'openai-completions',
      provider: PROVIDER,
      baseUrl: inferenceUrl,
      input: m.inputModalities.includes('image') ? ['text', 'image'] : ['text'],
      cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 },
      reasoning: levels !== undefined,
      ...(levels === undefined ? {} : { thinkingLevelMap: levels }),
      contextWindow,
      maxTokens,
      compat: polzaCompat(m.id),
    }
  }

  function autoPiModel() {
    return {
      id: MODEL,
      name: TITLE,
      api: 'openai-completions',
      provider: PROVIDER,
      baseUrl: inferenceUrl,
      input: ['text', 'image'],
      cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 },
      reasoning: true,
      thinkingLevelMap: { off: null, minimal: null, low: 'low', medium: null, high: 'high', xhigh: null, max: 'max' },
      contextWindow: FALLBACK_CONTEXT,
      maxTokens: FALLBACK_MAX_TOKENS,
      compat: polzaCompat(''),
    }
  }

  function buildProfile() {
    const api = openAICompletionsApi()
    const piModels = [...catalog.filter((m) => m.id !== MODEL).map(toPiModel), autoPiModel()]
    const piProvider = {
      id: PROVIDER,
      name: TITLE,
      baseUrl: inferenceUrl,
      auth: harnessApiKeyAuth(),
      getModels: () => piModels,
      stream: (model, context, options) => api.stream(model, context, withProvider(model, options)),
      streamSimple: (model, context, options) => api.streamSimple(model, context, withProvider(model, options)),
    }
    return {
      provider: PROVIDER,
      displayName: TITLE,
      piProvider,
      modelErrors: new Map(),
      configuredMaxTokens: new Map(),
      streamIdleTimeoutMs: 300_000,
      maxRequestImageBytes: 20_971_520,
      maxRequestImages: 50,
      imageOffloadCountQuantum: 10,
      requestImagePixelBudget: 4_194_304,
      requestImageMaxBytes: 1_048_576,
      maxImageBytes: 1_048_576,
      requestImageBudgetCount: Math.floor(20_971_520 * 3 / (4 * 1_048_576)),
    }
  }

  let profileCache = null
  const profiles = () => {
    if (profileCache === null || profileCache.epoch !== profileEpoch || profileCache.baseUrl !== baseUrl) {
      profileCache = { epoch: profileEpoch, baseUrl, map: new Map([[PROVIDER, buildProfile()]]) }
    }
    return profileCache.map
  }

  const autoInfo = () => ({
    provider: PROVIDER,
    id: MODEL,
    name: lastRoute.modelId === null ? 'авто' : lastRoute.displayName,
    description: lastRoute.modelId === null
      ? `${TITLE}: самая бюджетная подходящая модель Polza`
      : `${TITLE} → ${lastRoute.displayName}${lastRoute.providerName ? ` @ ${lastRoute.providerName}` : ''}`,
    inputModalities: ['text', 'image'],
    context: { contextWindow: FALLBACK_CONTEXT },
    defaultMaxTokens: FALLBACK_MAX_TOKENS,
    reasoning: {
      efforts: [
        { id: 'low', name: 'Low' },
        { id: 'high', name: 'High' },
        { id: 'max', name: 'Max' },
      ],
      defaultEffort: 'high',
    },
  })

  const cooldownPath = join(dshHome(), 'autorouter-polza', 'provider-cooldown.json')
  const providerCooldown = new Map()
  try {
    const saved = JSON.parse(readFileSync(cooldownPath, 'utf8'))
    const now = Date.now()
    for (const [name, until] of Object.entries(saved || {})) {
      if (typeof until === 'number' && until > now) providerCooldown.set(name, until)
    }
  } catch {}
  const saveProviderCooldown = () => {
    try {
      mkdirSync(dirname(cooldownPath), { recursive: true })
      writeFileSync(cooldownPath, JSON.stringify(Object.fromEntries(providerCooldown)))
    } catch {}
  }
  const activeExclusions = () => {
    const now = Date.now()
    const out = new Set()
    for (const [name, until] of providerCooldown) {
      if (until > now) out.add(name)
      else providerCooldown.delete(name)
    }
    return out
  }
  const markProviderBad = (name, errorText = '', ms = 10 * 60 * 1000) => {
    const toolsLimit = /at most \d+ tools|tools are allowed|too many tools/i.test(errorText)
    const actualMs = toolsLimit ? 24 * 60 * 60 * 1000 : ms
    const until = Date.now() + actualMs
    providerCooldown.set(name, until)
    let family = ''
    if (toolsLimit && name.includes('/')) {
      // Семейство (например, darkbloom/*) помечаем, только если сам ответ Polza
      // назвал этот хостинг (provider_name), иначе — лишь точный провайдер.
      const candidate = name.slice(0, name.indexOf('/'))
      const named = /"provider_name"\s*:\s*"([^"]+)"/i.exec(errorText)?.[1]?.toLowerCase()
      if (named === candidate.toLowerCase()) {
        family = candidate
        for (const m of catalog) {
          for (const p of m.providers) {
            if (p.name.startsWith(`${family}/`)) providerCooldown.set(p.name, until)
          }
        }
      }
    }
    saveProviderCooldown()
    log(`PROVIDER_COOLDOWN ${name}${family ? ` (семейство ${family}/*)` : ''} на ${Math.round(actualMs / 60000)} мин${toolsLimit ? ' (лимит инструментов)' : ''}`)
  }

  class AutoPolzaAdapter extends PiAiAdapter {
    providerInfo(provider) {
      return { id: provider, name: TITLE }
    }

    listModels(provider) {
      if (provider !== PROVIDER) return super.listModels(provider)
      return Promise.resolve([{
        provider: PROVIDER,
        id: MODEL,
        name: lastRoute.modelId === null ? 'авто' : lastRoute.displayName,
        description: lastRoute.modelId === null
          ? `${TITLE}: самая бюджетная подходящая модель Polza`
          : `${TITLE} → ${lastRoute.displayName}${lastRoute.providerName ? ` @ ${lastRoute.providerName}` : ''}`,
        inputModalities: ['text', 'image'],
        badge: { text: { en: TITLE, ru: TITLE }, tone: 'info' },
      }])
    }

    resolveModel(provider, model, signal) {
      if (provider === PROVIDER && model === MODEL) return Promise.resolve(autoInfo())
      return super.resolveModel(provider, model, signal)
    }

    async prepareCall(provider, model, signal) {
      if (provider === PROVIDER && model === MODEL) {
        return { model: autoInfo(), stream: (options) => this.stream(options) }
      }
      return super.prepareCall(provider, model, signal)
    }

    async *stream(options) {
      if (options.provider !== PROVIDER || options.model !== MODEL) {
        yield* super.stream(options)
        return
      }
      const excluded = activeExclusions()
      const excludedModels = new Set()
      let attempts = 0
      let lastFailureMessage = null
      const maxAttempts = 8
      for (;;) {
        let decision
        try {
          decision = await chooseFor(options, { excludeProviders: excluded, excludeModels: excludedModels, forceReroute: attempts > 0 })
        } catch (error) {
          log(`STREAM ERROR ${error?.stack ?? error}`)
          if (error instanceof LlmError && error.code === 'NO_MODEL') {
            // Нет ни одного подходящего кандидата (пулы/cooldown/фильтры) — отдаём
            // PROVIDER_ERROR, чтобы dsh-llm-failover увёл сессию на резерв.
            throw new LlmError(
              `AutoRouter-Polz: нет подходящего кандидата Polza${lastFailureMessage !== null ? ` (последняя ошибка: ${lastFailureMessage})` : ''}: ${error.message}`,
              'PROVIDER_ERROR',
              { cause: error },
            )
          }
          throw error
        }
        // фактический лимит вывода: не даём запросу выйти за окно выбранной модели
        const windowLeft = decision.ctxWindow - decision.promptTokens - 1024
        const targetMaxTokens = Math.max(512, Math.min(options.maxTokens ?? FALLBACK_MAX_TOKENS, decision.maxOut ?? FALLBACK_MAX_TOKENS, windowLeft))
        applyDecision(decision, options)
        pinContext.enterWith({ modelId: decision.model.id, provider: decision.provider.name })
        log(`STREAM start model=${decision.model.id} provider=${decision.provider.name} effort=${options.reasoningEffort ?? '-'} maxTokens=${targetMaxTokens} attempt=${attempts + 1}`)
        let firstContent = false
        const pre = []
        let failure = null
        let thrown = null
        try {
          const requestOptions = {
            ...options,
            provider: PROVIDER,
            model: decision.model.id,
            maxTokens: targetMaxTokens,
            messages: rewriteReplayMessages(options.messages, {
              provider: PROVIDER,
              model: MODEL,
              targetModelId: decision.model.id,
            }),
          }
          const inner = super.stream(requestOptions)
          for await (const chunk of inner) {
            if (!firstContent) {
              if (chunk && typeof chunk === 'object' && chunk.type !== 'usage' && chunk.type !== 'finish') {
                firstContent = true
                for (const c of pre) {
                  if (c?.type === 'usage') recordUsage(decision, options, c.usage)
                  yield c
                }
                pre.length = 0
                yield chunk
                continue
              }
              if (chunk?.type === 'finish' && chunk.reason?.kind === 'error') {
                failure = chunk
                break
              }
              pre.push(chunk)
              continue
            }
            if (chunk?.type === 'usage') recordUsage(decision, options, chunk.usage)
            yield chunk
          }
        } catch (error) {
          thrown = error
          log(`STREAM throw ${error?.stack ?? error}`)
        }
        if (firstContent) {
          if (thrown !== null) throw thrown
          return
        }
        // пользователь отменил запрос — не перебираем провайдеров
        if (options.signal?.aborted) {
          if (failure !== null) { yield failure; return }
          throw thrown
        }
        // до первого контента не дошли: либо finish-error, либо throw, либо пустой поток
        if (failure !== null || thrown !== null) {
          const errCode = failure?.reason?.failure?.code ?? thrown?.code ?? ''
          const msg = failure?.reason?.failure?.message ?? thrown?.message ?? 'unknown'
          const disposition = classifyProviderFailure({
            code: errCode,
            message: msg,
            signalAborted: options.signal?.aborted === true,
          })
          if (disposition.action === 'abort') {
            if (failure !== null) { yield failure; return }
            throw thrown
          }
          if (disposition.action === 'fail-fast') {
            log(`PROVIDER_FATAL ${decision.model.id}@${decision.provider.name} code=${errCode}: ${msg.slice(0, 300)}`)
            if (failure !== null) { yield failure; return }
            throw thrown
          }
          lastFailureMessage = msg
          const willRetry = attempts + 1 < maxAttempts
          log(`PROVIDER_FAIL ${decision.model.id}@${decision.provider.name} code=${errCode} ` +
            `cooldown=${disposition.cooldown ? 'yes' : 'no'}: ${msg.slice(0, 500)}${willRetry ? ' -> retry' : ' -> exhausted'}`)
          // на время этого запроса провайдер исключаем в любом случае (даже без
          // глобального cooldown), иначе повтор может снова выбрать тот же маршрут
          excluded.add(decision.provider.name)
          if (errCode === 'CONTEXT_WINDOW_EXCEEDED') excludedModels.add(decision.model.id)
          if (disposition.cooldown) markProviderBad(decision.provider.name, msg)
          if (willRetry) {
            attempts++
            continue
          }
          // Все кандидаты Polza перебраны: отдаём общий PROVIDER_ERROR, чтобы
          // dsh-llm-failover мог увести агентскую сессию на резерв (deepseek-flash).
          throw new LlmError(
            `AutoRouter-Polz: все ${maxAttempts} попытки маршрутизации через Polza неудачны (последняя: ${decision.model.id}@${decision.provider.name}): ${msg}`,
            'PROVIDER_ERROR',
            thrown instanceof Error ? { cause: thrown } : undefined,
          )
        }
        // поток завершился без контента и без ошибки — отдаём накопленное
        for (const c of pre) {
          if (c?.type === 'usage') recordUsage(decision, options, c.usage)
          yield c
        }
        return
      }
    }
  }

  let lastReplayLog = 0
  const adapter = new AutoPolzaAdapter({
    profiles,
    resolveApiKey,
    auth: {
      credentials: {
        read: () => Promise.resolve(undefined),
        list: () => Promise.resolve([]),
        modify: (_id, fn) => fn(undefined),
        delete: () => Promise.resolve(),
      },
      authContext: {
        env: () => Promise.resolve(undefined),
        fileExists: () => Promise.resolve(false),
      },
    },
    resolveAttachments: () => services.attachments,
    resolveImageAccess: (attachments, ref) => resolveImageAttachmentAccess(attachments, (hostPath) => services.fs?.processPathFromHostPath(hostPath), ref),
    onReplayDegrade: ({ model, reason }) => {
      // при смене модели в истории это ожидаемо и повторяется на каждое сообщение — не спамим
      if (Date.now() - lastReplayLog > 300_000) {
        lastReplayLog = Date.now()
        log(`REPLAY degrade ${model}: ${reason}`)
      }
    },
  })

  ctx.llm.registerAdapter([PROVIDER], adapter)

  // маршрут состояния для иконки в пикере (клиент читает api/autorouter-polza/state)
  ctx.inject(['connection'], (scope) => {
    scope.effect(() => scope.connection.fetch.register({
      path: '/api/autorouter-polza/state',
      methods: ['GET'],
      requestBody: 'buffered',
      fetch: async () => Response.json({
        provider: PROVIDER,
        modelId: lastRoute.modelId,
        displayName: lastRoute.displayName,
        providerName: lastRoute.providerName,
        iconSlug: lastRoute.iconSlug,
        tier: lastRoute.tier,
        cost: lastRoute.cost,
        updatedAt: lastRoute.updatedAt,
      }, { headers: { 'cache-control': 'no-store' } }),
    }), 'autorouter-polza: state route')
  })


  // фоновое обновление каталога и первичная загрузка (не блокируя старт)
  ctx.effect(() => {
    const timer = setInterval(() => { refreshCatalog(false).catch(() => {}) }, Math.max(0.25, config.catalogTtlHours) * 3_600_000)
    timer.unref?.()
    currentKey().then((key) => { if (key !== undefined) return refreshCatalog(false) }).catch(() => {})
    return () => clearInterval(timer)
  }, 'autorouter-polza: catalog timer')

  ctx.on('credentials/reference-updated', (ref) => {
    if (ref === keyRef()) {
      refreshCatalog(true).catch(() => {})
    }
  })

  ctx.on('loader/volatile-update', () => {
    profileEpoch++
    emitModelsUpdated()
  })

  log(`START provider=${PROVIDER} base=${baseUrl} catalog=${catalog.length}`)
}
