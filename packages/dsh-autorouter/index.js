/**
 * dsh-autorouter — виртуальный провайдер `autorouter` (0.3.2).
 *
 * Запрос выбирает ступень сложности (длина/маркеры/параллельность) и идёт по
 * приоритетной цепочке моделей из конфигурации `chain`. Отказ модели (AUTH, QUOTA,
 * TIMEOUT, NO_ADAPTER, 429, NETWORK…) — переключение на следующий пункт цепочки;
 * `${provider}/${model}@${effort}` в журнале. Ядро DSH не патчится.
 *
 * Приоритетная цепочка по умолчанию:
 *   deepseek-chat high → deepseek-chat max → deepseek-reasoner high → deepseek-reasoner max
 *   → glm-5.3-flash low → glm-5.3-flash high → glm-5.3-flash max
 *   → deepseek-v4.1-flash low → deepseek-v4.1-flash high → deepseek-v4.1-flash max
 *
 * Старт по сложности (выбор владельца 16.12.2026):
 *   простой/короткий → deepseek-chat high;
 *   сложный (маркеры / ≥ 6000 симв. / ≥ 3 блоков кода) → deepseek-reasoner high;
 *   очень длинный (> 40000) / параллельный → deepseek-reasoner max;
 *   при отказе — вниз по цепочке (chat max остаётся в цепочке для простых запросов).
 * При `mode=api` веб-модели пропускаются, старт: simple → glm-5.3-flash low,
 * complex → glm-5.3-flash high, large → glm-5.3-flash max.
 */

import { appendFileSync, renameSync, statSync, readFileSync, writeFileSync, mkdirSync } from 'node:fs'
import { execFile } from 'node:child_process'
import { promisify } from 'node:util'

const execFileAsync = promisify(execFile)

export const name = 'dsh-autorouter'
export const inject = ['llm']

const PROVIDER = 'autorouter'
const MODEL = 'auto'
const LOG_MAX_BYTES = 2 * 1024 * 1024
const VERSION = (() => {
  try { return JSON.parse(readFileSync(new URL('./package.json', import.meta.url), 'utf8')).version || 'unknown' } catch { return 'unknown' }
})()

/** Модели — как в окне чата DSH; effort — low/high/max из селектора. */
export const DEFAULT_CHAIN = [
  { provider: 'deepseek-web', model: 'deepseek-chat', effort: 'high' },
  { provider: 'deepseek-web', model: 'deepseek-chat', effort: 'max' },
  { provider: 'deepseek-web', model: 'deepseek-reasoner', effort: 'high' },
  { provider: 'deepseek-web', model: 'deepseek-reasoner', effort: 'max' },
  { provider: 'zai', model: 'glm-5.3-flash', effort: 'low' },
  { provider: 'zai', model: 'glm-5.3-flash', effort: 'high' },
  { provider: 'zai', model: 'glm-5.3-flash', effort: 'max' },
  { provider: 'deepseek-official', model: 'deepseek-flash', effort: 'low' },
  { provider: 'deepseek-official', model: 'deepseek-flash', effort: 'high' },
  { provider: 'deepseek-official', model: 'deepseek-flash', effort: 'max' },
]

const WEB_START = {
  simple: { provider: 'deepseek-web', model: 'deepseek-chat', effort: 'high' },
  complex: { provider: 'deepseek-web', model: 'deepseek-reasoner', effort: 'high' },
  large: { provider: 'deepseek-web', model: 'deepseek-reasoner', effort: 'max' },
}
const API_START_EFFORT = { simple: 'low', complex: 'high', large: 'max' }

const DEFAULTS = {
  log: '/var/log/dsh-autorouter.log',
  cheapMaxChars: 6000,
  reasonerMaxChars: 40000,
  complexMarkers: [
    'архитектур', 'рефактор', 'почему не работает', 'отлад', 'дебаг', 'debug',
    'root cause', 'оптимизац', 'спроектир', 'миграц', 'докажи', 'выведи формулу',
    'пошагово разбер', 'сложн', 'не работает', 'исправь', 'найди причину',
    'analyze', 'design', 'refactor', 'optimize', 'migrate', 'prove',
  ],
  parallelMarkers: [
    'параллельн', 'одновременно', 'несколько задач', 'массов', 'по всем файлам',
    'все файлы', 'цикл по', 'batch', 'по каждому', 'во всех',
  ],
  chain: DEFAULT_CHAIN,
  failoverCodes: [
    'AUTH', 'INVALID_CREDENTIAL', 'QUOTA', 'ACCOUNT_QUOTA', 'TIMEOUT',
    'NO_ADAPTER', 'HTTP_401', 'HTTP_403', 'HTTP_429', 'NETWORK', 'RATE_LIMIT',
    'CONTEXT_WINDOW_EXCEEDED', 'SERVER', 'TRANSPORT', 'EMPTY_RESPONSE',
    'HTTP_500', 'HTTP_502', 'HTTP_503', 'HTTP_504', 'PROVIDER_ERROR',
  ],
  // Аварийное переключение DeepSeek Web на следующий живой аккаунт (17.12.2026):
  // при отказе веб-канала/аккаунта (AUTH, RATE_LIMIT, TRANSPORT, SERVER, PROVIDER_ERROR —
  // включая 40303 CHALLENGE_REQUIRED и RISK_DEVICE_DETECTED) вызывается helper, который
  // probe'ит аккаунты, пишет activeId и гасит старый транспорт; затем тот же запрос
  // повторяется на новом аккаунте. Нет живого аккаунта → mode=api и продолжение на API.
  accountFailover: {
    enabled: true,
    command: '/usr/local/sbin/x1o-deepseek-web-failover',
    timeoutMs: 45000,
    retryDelayMs: 700,
    maxSwitches: 3,
  },
  // Коды отказа самого канала: только они переводят глобальный режим в api.
  modeSwitchCodes: [
    'AUTH', 'INVALID_CREDENTIAL', 'QUOTA', 'ACCOUNT_QUOTA', 'TIMEOUT',
    'NO_ADAPTER', 'HTTP_401', 'HTTP_403', 'HTTP_429', 'NETWORK', 'RATE_LIMIT',
  ],
  contextWindow: 1048576,
  defaultMaxTokens: 32768,
  effort: { simple: 'high', complex: 'high', large: 'max' },
}

/** Текст одного блока/сообщения без привязки к внутренним типам. */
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

/** Последний пользовательский ввод + его размер и признаки. */
export function analyze(messages = [], cfg = DEFAULTS) {
  const users = messages.filter((m) => m && m.role === 'user')
  const last = users.length > 0 ? users[users.length - 1] : undefined
  const text = messageText(last)
  // Отсекаем служебный рантайм-контекст, который DSH дописывает к сообщению:
  // иначе его слова («параллельно», «архитектура») ложно включали бы сложный маршрут.
  const cut = text.search(/Current runtime context|Текущий рантайм-контекст/i)
  const prompt = cut > 0 ? text.slice(0, cut) : text
  const chars = prompt.length
  const hay = prompt.toLowerCase()
  const complex = (cfg.complexMarkers || DEFAULTS.complexMarkers).some((m) => hay.includes(m))
  const parallel = (cfg.parallelMarkers || DEFAULTS.parallelMarkers).some((m) => hay.includes(m))
  const fences = (prompt.match(/```/g) || []).length
  return { chars, complex, parallel, fences, text: prompt }
}

/** Ступень сложности: simple / complex / large. */
export function complexity(messages = [], cfg = DEFAULTS) {
  const a = analyze(messages, cfg)
  const cheapMax = cfg.cheapMaxChars ?? DEFAULTS.cheapMaxChars
  const reasonerMax = cfg.reasonerMaxChars ?? DEFAULTS.reasonerMaxChars
  if (a.parallel) return { ...a, tier: 'large', reason: 'параллельная/пакетная задача' }
  if (a.chars > reasonerMax) return { ...a, tier: 'large', reason: `длина ${a.chars} > ${reasonerMax}` }
  if (a.chars >= cheapMax) return { ...a, tier: 'complex', reason: `длина ${a.chars} ≥ ${cheapMax}` }
  if (a.complex) return { ...a, tier: 'complex', reason: 'маркер сложности' }
  if (a.fences >= 3) return { ...a, tier: 'complex', reason: `блоков кода: ${a.fences}` }
  return { ...a, tier: 'simple', reason: 'короткий простой запрос' }
}

/** Старый API: {route, reason, chars, …, target} — route = tier. */
export function decide(messages, cfg = DEFAULTS) {
  const c = complexity(messages, cfg)
  const chain = chainFor(cfg, c.tier, false)
  return { ...c, route: c.tier, target: chain[0] }
}

/** Путь к файлу режима; в тестах переопределяется DSH_AUTOROUTER_MODE_FILE. */
const modeFile = () => process.env.DSH_AUTOROUTER_MODE_FILE || '/var/lib/dsh-autorouter/mode.json'

/** Текущий режим канала. Правило владельца: пока веб-канал не подтверждён вручную,
 *  весь трафик идёт через API; проверка — только кнопкой в дашборде. */
export function readMode() {
  try {
    const raw = readFileSync(modeFile(), 'utf8')
    const data = JSON.parse(raw)
    return data && data.mode === 'api' ? 'api' : 'web'
  } catch {
    return 'web'
  }
}

export function writeMode(mode, reason) {
  try {
    const file = modeFile()
    mkdirSync(file.replace(/\/[^/]+$/, ''), { recursive: true })
    writeFileSync(file, JSON.stringify({ mode, reason: String(reason).slice(0, 300), at: new Date().toISOString() }, null, 0))
  } catch {
    /* режим не должен ломать запрос */
  }
}

/** Чанк с реальным содержимым ответа. Служебные (start/metadata) не считаются:
 *  иначе отказ в `finish` после `start` прошёл бы клиенту без запасного хода. */
const isContentChunk = (chunk) => {
  if (chunk == null || typeof chunk !== 'object') return false
  if (chunk.type === 'finish' || chunk.type === 'usage') return false
  if (typeof chunk.text === 'string' && chunk.text.length > 0) return true
  if (typeof chunk.reasoning === 'string' && chunk.reasoning.length > 0) return true
  if (chunk.toolCall || chunk.image || chunk.audio || chunk.block) return true
  return /text|delta|reason|think|tool|content/i.test(String(chunk.type || ''))
}
const failureOf = (chunk) =>
  chunk?.type === 'finish' && chunk.reason?.kind === 'error' ? chunk.reason.failure : undefined

const isWebChannel = (_cfg, target) => target.provider === 'deepseek-web'

function chainOf(cfg) {
  const list = Array.isArray(cfg.chain) && cfg.chain.length ? cfg.chain : DEFAULT_CHAIN
  return list.filter((t) => t && t.provider && t.model)
    .map((t) => ({ provider: t.provider, model: t.model, effort: t.effort || 'high' }))
}

/** Цепочка попыток от выбранной стартовой модели вниз по приоритету.
 *  forced=true (mode=api): веб-модели пропускаются, старт — первая не-веб запись
 *  с усилием ступени (simple→low, complex→high, large→max). */
export function chainFor(cfg, tier = 'simple', forced = false) {
  const all = chainOf(cfg)
  if (!forced) {
    const want = WEB_START[tier] || WEB_START.simple
    let idx = all.findIndex((t) => t.provider === want.provider && t.model === want.model && t.effort === want.effort)
    if (idx < 0) idx = all.findIndex((t) => t.effort === want.effort)
    if (idx < 0) idx = 0
    return all.slice(idx)
  }
  const nonweb = all.filter((t) => t.provider !== 'deepseek-web')
  const wantEffort = API_START_EFFORT[tier] || 'low'
  let idx = nonweb.findIndex((t) => t.effort === wantEffort)
  if (idx < 0) idx = 0
  return nonweb.slice(idx)
}

/** Коды, при которых смена аккаунта не поможет (свойство модели/адаптера). */
const ACCOUNT_SKIP_CODES = new Set(['CONTEXT_WINDOW_EXCEEDED', 'NO_ADAPTER'])
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

/** Позвать helper аварийного переключения аккаунта. Возвращает {ok, tried, from, to, ...}. */
async function failoverAccount(cfg, code, exclude) {
  const af = cfg.accountFailover || {}
  if (af.enabled === false || !af.command) return { ok: false, tried: false, error: 'disabled' }
  const args = ['--json', '--reason', String(code || 'unknown')]
  if (exclude.length > 0) args.push('--exclude', exclude.join(','))
  try {
    const { stdout } = await execFileAsync(af.command, args, { timeout: af.timeoutMs || 45000, maxBuffer: 1024 * 1024 })
    const lines = String(stdout || '').trim().split('\n').filter(Boolean)
    const j = JSON.parse(lines[lines.length - 1] || '{}')
    if (j && j.ok && j.next_id) {
      return { ok: true, tried: true, from: j.from_id || '', to: j.next_id, already: !!j.already_switched, probed: j.probed || [] }
    }
    return { ok: false, tried: true, error: j?.error || 'no_working_account', from: j?.from_id || '' }
  } catch (error) {
    return { ok: false, tried: true, error: String(error?.message || error).slice(0, 160), from: '' }
  }
}

export function apply(ctx, config = {}) {
  const cfg = {
    ...DEFAULTS,
    ...config,
    chain: Array.isArray(config.chain) && config.chain.length
      ? config.chain
      : (config.routes && Array.isArray(config.routes.chain) ? config.routes.chain : DEFAULTS.chain),
    complexMarkers: config.complexMarkers || DEFAULTS.complexMarkers,
    parallelMarkers: config.parallelMarkers || DEFAULTS.parallelMarkers,
    failoverCodes: config.failoverCodes || DEFAULTS.failoverCodes,
    modeSwitchCodes: config.modeSwitchCodes || DEFAULTS.modeSwitchCodes,
    accountFailover: config.accountFailover === false
      ? { enabled: false }
      : { ...DEFAULTS.accountFailover, ...(config.accountFailover || {}) },
    effort: { ...DEFAULTS.effort, ...(config.effort || {}) },
  }

  const log = (line) => {
    try {
      const stamp = new Date().toISOString()
      const file = cfg.log
      try {
        if (statSync(file).size > LOG_MAX_BYTES) renameSync(file, `${file}.1`)
      } catch {
        /* файла ещё нет */
      }
      appendFileSync(file, `${stamp} ${line}\n`)
    } catch {
      /* журнал не должен ломать запрос */
    }
  }

  const call = (options, target, effort) => ctx.llm.stream({
    ...options, provider: target.provider, model: target.model, reasoningEffort: effort,
  })

  /** Одна попытка: буферизуем начало, пока нет контента — отказ ещё можно переиграть. */
  async function* attempt(options, target, tier, effort) {
    const head = []
    let contentSeen = false
    let iter
    try {
      iter = call(options, target, effort)[Symbol.asyncIterator]()
    } catch (error) {
      return { failure: { code: String(error?.code || '') }, error }
    }
    try {
      for (;;) {
        const { value, done } = await iter.next()
        if (done) break
        if (contentSeen) {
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

  async function* run(options) {
    const aux = typeof options.purpose === 'string'
    const forced = readMode() === 'api'
    const c = aux
      ? { chars: 0, complex: false, parallel: false, fences: 0, tier: 'simple', reason: `служебный запрос (${options.purpose})` }
      : complexity(options.messages, cfg)
    const chain = chainFor(cfg, c.tier, forced)
    if (chain.length === 0) throw new Error('autorouter: пустая цепочка моделей')
    const override = options.reasoningEffort
    const effortOf = (t) => override ?? t.effort ?? cfg.effort[c.tier] ?? 'high'
    const reason = c.reason + (forced ? ' · режим api (веб-канал не подтверждён)' : '')
    log(
      `route=${c.tier} ${chain.map((t) => `${t.provider}/${t.model}@${effortOf(t)}`).join(' -> ')} ` +
      `chars=${c.chars || 0} reason="${reason}"${forced ? ' mode=api' : ''}`,
    )

    let queue = chain
    let accountExclude = []
    let accountSwitches = 0
    const maxAccountSwitches = Math.max(0, Number(cfg.accountFailover?.maxSwitches ?? 3))
    while (queue.length > 0) {
      const current = queue[0]
      const result = yield* attempt(options, current, c.tier, effortOf(current))
      if (!result.failure) return
      const code = String(result.failure.code || '')
      const switchable = cfg.failoverCodes.includes(code)
      const web = isWebChannel(cfg, current)
      const why = result.error ? String(result.error?.code || result.error?.message || result.error).slice(0, 120) : code
      // Режим api — только при отказе канала (AUTH/QUOTA/…), а не отдельной модели.
      let channelDown = web && switchable && cfg.modeSwitchCodes.includes(code)
      let rest = switchable ? queue.slice(1) : []
      // Переполнение контекста — свойство модели: пропускаем её повторы с другим усилием.
      if (switchable && code === 'CONTEXT_WINDOW_EXCEEDED') {
        rest = rest.filter((t) => !(t.provider === current.provider && t.model === current.model))
      } else if (web && switchable && !ACCOUNT_SKIP_CODES.has(code) && accountSwitches < maxAccountSwitches) {
        // Сначала пробуем следующий живой аккаунт DeepSeek Web — в рамках этого же запроса.
        const af = await failoverAccount(cfg, code, accountExclude)
        if (af.ok) {
          accountSwitches += 1
          if (af.from && !accountExclude.includes(af.from)) accountExclude.push(af.from)
          log(`ACCOUNT_FAILOVER ${af.from || '?'} -> ${af.to} code=${why}${af.already ? ' (already switched)' : ''}`)
          await sleep(Math.max(0, Number(cfg.accountFailover?.retryDelayMs ?? 700)))
          queue = [current, ...rest]
          continue
        }
        if (af.from && !accountExclude.includes(af.from)) accountExclude.push(af.from)
        log(`ACCOUNT_FAILOVER none code=${why} (${af.error || 'no next'})`)
        // Нет живого аккаунта: переводим режим в api, чтобы запрос продолжился на API-цепочке
        // без прерывания (для канальных кодов, PROVIDER_ERROR и любого отказа после probe).
        if (af.tried) channelDown = true
        else if (cfg.modeSwitchCodes.includes(code) || code === 'PROVIDER_ERROR') channelDown = true
      }
      if (web && switchable && code === 'PROVIDER_ERROR') channelDown = true
      if (channelDown) writeMode('api', `failover code=${code}`)
      // Веб-канал только что признан недоступным: остальные веб-модели в этом же запросе пропускаем.
      if (channelDown) rest = rest.filter((t) => t.provider !== 'deepseek-web')
      const next = rest[0]
      if (!next) {
        log(`FAIL ${current.provider}/${current.model}@${effortOf(current)} code=${why} (запасного хода нет)`)
        for (const buffered of result.head || []) yield buffered
        if (result.finish) yield result.finish
        else throw result.error || new Error(code || 'llm stream failed')
        return
      }
      log(`FAILOVER ${current.provider}/${current.model}@${effortOf(current)} -> ${next.provider}/${next.model}@${effortOf(next)} code=${why}`)
      queue = rest
    }
  }

  const adapter = {
    providerInfo(provider) {
      return { id: provider, name: 'AutoRouter' }
    },
    providerRetryPolicy() {
      return undefined // обычная политика повторов DSH
    },
    imageRequestPricing() {
      return undefined
    },
    imageRequestTarget(_provider, _model, image) {
      return { width: image.width, height: image.height, maxBytes: image.bytes }
    },
    async listModels(provider) {
      return [
        {
          provider,
          id: MODEL,
          name: 'AutoRouter · авто',
          description:
            'Приоритетная цепочка: deepseek-chat high → max → deepseek-reasoner high → max → ' +
            'glm-5.3-flash low → high → max → DeepSeek-V4.1-Flash low → high → max; ' +
            'старт по сложности запроса, при отказе — следующая модель цепочки.',
        },
      ]
    },
    async resolveModel(provider, model) {
      return {
        provider,
        id: model,
        name: 'AutoRouter · авто',
        description: 'Автоматический выбор модели и провайдера под задачу.',
        context: { contextWindow: cfg.contextWindow },
        defaultMaxTokens: cfg.defaultMaxTokens,
        inputModalities: ['text'],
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
  ctx.logger?.info?.(`dsh-autorouter: provider "${PROVIDER}" зарегистрирован, модель "${MODEL}"`)
  log(`start plugin dsh-autorouter ${VERSION}`)
}
