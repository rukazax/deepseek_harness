/**
 * dsh-autorouter — виртуальный провайдер `autorouter`.
 *
 * Зачем: держать самый дешёвый маршрут по умолчанию и автоматически поднимать
 * ставку только когда это оправдано длиной/сложностью запроса, а при отказе
 * бесплатного веб-канала — бесшумно переезжать на платный API и продолжать работу.
 *
 * Как устроено: плагин регистрирует адаптер через публичный `ctx.llm.registerAdapter`
 * и делегирует запрос через публичный `ctx.llm.stream()` другому провайдеру.
 * Ядро DSH не патчится; всё живёт в профиле и в его `cordis.patch.yml`.
 *
 * Маршруты (настраиваются в конфиге плагина):
 *   cheap  → deepseek-web / deepseek-chat      (бесплатно, thinking off)
 *   deep   → deepseek-web / deepseek-reasoner  (бесплатно, thinking on)
 *   api    → deepseek-official / deepseek-flash (платно, без лимитов 60 с / 16k)
 */

import { appendFileSync, renameSync, statSync } from 'node:fs'

export const name = 'dsh-autorouter'
export const inject = ['llm']

const PROVIDER = 'autorouter'
const MODEL = 'auto'
const LOG_MAX_BYTES = 2 * 1024 * 1024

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
  routes: {
    cheap: { provider: 'deepseek-web', model: 'deepseek-chat' },
    deep: { provider: 'deepseek-web', model: 'deepseek-reasoner' },
    api: { provider: 'deepseek-official', model: 'deepseek-flash' },
  },
  failoverCodes: [
    'AUTH', 'INVALID_CREDENTIAL', 'QUOTA', 'ACCOUNT_QUOTA', 'TIMEOUT',
    'NO_ADAPTER', 'HTTP_401', 'HTTP_403', 'HTTP_429', 'NETWORK', 'RATE_LIMIT',
  ],
  contextWindow: 1048576,
  defaultMaxTokens: 32768,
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
  // иначе его слова («параллельно», «архитектура») ложно включают сложный маршрут.
  const cut = text.search(/Current runtime context|Текущий рантайм-контекст/i)
  const prompt = cut > 0 ? text.slice(0, cut) : text
  const chars = prompt.length
  const hay = prompt.toLowerCase()
  const complex = cfg.complexMarkers.some((m) => hay.includes(m))
  const parallel = cfg.parallelMarkers.some((m) => hay.includes(m))
  const fences = (prompt.match(/```/g) || []).length
  return { chars, complex, parallel, fences, text: prompt }
}

/** Куда отправить запрос: правило по длине/сложности, затем failover в API. */
export function decide(messages, cfg = DEFAULTS) {
  const { chars, complex, parallel, fences } = analyze(messages, cfg)
  let route = 'cheap'
  let reason = 'короткий простой запрос'
  if (parallel) {
    route = 'api'
    reason = 'параллельная/пакетная задача'
  } else if (chars > cfg.reasonerMaxChars) {
    route = 'api'
    reason = `длина ${chars} > ${cfg.reasonerMaxChars}`
  } else if (chars >= cfg.cheapMaxChars) {
    route = 'deep'
    reason = `длина ${chars} ≥ ${cfg.cheapMaxChars}`
  } else if (complex) {
    route = 'deep'
    reason = 'маркер сложности'
  } else if (fences >= 3) {
    route = 'deep'
    reason = `блоков кода: ${fences}`
  }
  return { route, reason, chars, complex, parallel, fences, target: cfg.routes[route] }
}

const isContentChunk = (chunk) => chunk != null && chunk.type !== 'finish' && chunk.type !== 'usage'
const failureOf = (chunk) =>
  chunk?.type === 'finish' && chunk.reason?.kind === 'error' ? chunk.reason.failure : undefined

export function apply(ctx, config = {}) {
  const cfg = {
    ...DEFAULTS,
    ...config,
    routes: { ...DEFAULTS.routes, ...(config.routes || {}) },
    complexMarkers: config.complexMarkers || DEFAULTS.complexMarkers,
    parallelMarkers: config.parallelMarkers || DEFAULTS.parallelMarkers,
    failoverCodes: config.failoverCodes || DEFAULTS.failoverCodes,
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

  const call = (options, target) =>
    ctx.llm.stream({ ...options, provider: target.provider, model: target.model })

  async function* run(options) {
    const aux = typeof options.purpose === 'string'
    const d = aux
      ? { route: 'cheap', reason: `служебный запрос (${options.purpose})`, chars: 0, target: cfg.routes.cheap }
      : decide(options.messages, cfg)

    log(`route=${d.route} ${d.target.provider}/${d.target.model} chars=${d.chars} reason="${d.reason}"`)

    // Буферизуем самое начало: пока не пришёл контент, отказ ещё можно переиграть.
    const head = []
    let contentSeen = false
    let iter = call(options, d.target)[Symbol.asyncIterator]()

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
        if (failure) {
          const switchable = cfg.failoverCodes.includes(String(failure.code))
          if (switchable && d.target.provider !== cfg.routes.api.provider) {
            log(
              `FAILOVER ${d.target.provider}/${d.target.model} -> ${cfg.routes.api.provider}/${cfg.routes.api.model} code=${failure.code}`,
            )
            yield* call(options, cfg.routes.api)
            return
          }
          for (const buffered of head) yield buffered
          yield value
          return
        }
        head.push(value)
      }
      for (const buffered of head) yield buffered
    } catch (error) {
      if (!contentSeen && d.target.provider !== cfg.routes.api.provider) {
        log(`FAILOVER(throw) ${d.target.provider}/${d.target.model} -> api: ${String(error?.code || error?.message || error).slice(0, 120)}`)
        yield* call(options, cfg.routes.api)
        return
      }
      throw error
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
            'Самый дешёвый подходящий маршрут: короткое — deepseek-chat, сложное — deepseek-reasoner, ' +
            'длинное/параллельное — API; при отказе веб-канала автоматически уходит на API.',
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
  log('start plugin dsh-autorouter 0.1.0')
}
