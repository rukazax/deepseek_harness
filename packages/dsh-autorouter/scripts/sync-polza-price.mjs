#!/usr/bin/env node
/**
 * Синхронизация реальной стоимости Polza для AutoRouter.
 *
 * Что делает:
 *   1. Читает живой каталог Polza: GET /api/v1/models/<model> (без ключа).
 *   2. Берёт providers[] с реальными RUB-ценами (prompt/cache_read/completion)
 *      и уровнями reasoning. Для AutoRouter нужен low, для служебных вызовов —
 *      none (в Polza это off); берём провайдеров, умеющих оба.
 *   3. Выбирает самого дешёвого среди провайдеров, совместимых с уровнями
 *      off/low/medium/high (их объявляет модель AutoRouter). Уровни считаются
 *      ровно как в polza-плагине DSH: reasoning.mandatory === true — единственный
 *      признак обязательности; reasoning_toggle=ignored/rejected не делает
 *      уровень off недоступным. Поэтому scx-ai-gp (самый дешёвый) совместим.
 *      Список всех совместимых провайдеров (cheapest first) пишется в meta.pin —
 *      AutoRouter сам выставляет его в modelProviders Polza.
 *   4. Пишет в /etc/x1o/model-prices.json:
 *        rub_models["polza/deepseek/deepseek-v4.1-flash-1214"] = {input_miss,input_hit,output}
 *        polza = {model, provider, top_provider, efforts, pin, fetched_at, source, candidates, ...}
 *      AutoRouter читает этот файл на каждом запросе (перезагрузка не нужна).
 *
 * Важно (подтверждено live 23.12.2026, session-81a47e33): точная стоимость
 * запроса приходит только в ответе Polza — usage.cost_rub; каталог даёт
 * минимальную («от») цену. Поэтому мы фиксируем самого дешёвого провайдера
 * (AutoRouter выставляет modelProviders в /root/.dsh/polza/settings.json через
 * HTTP API Polza-плагина) и считаем по его реальному прайсу; после ответа
 * AutoRouter логирует оценку по этому прайсу, а при наличии usage.cost_rub
 * использует фактическую стоимость.
 *
 * Запуск:
 *   node scripts/sync-polza-price.mjs [--write] [--file PATH] [--url URL]
 * Без --write печатает сводку и не меняет файл.
 */
import { readFileSync, writeFileSync, renameSync } from 'node:fs'
import { pathToFileURL } from 'node:url'

export const MODEL = 'deepseek/deepseek-v4.1-flash-1214'
export const MODEL_URL = `https://polza.ai/api/v1/models/${MODEL}`
export const DEFAULT_PRICE_FILE = '/etc/x1o/model-prices.json'
export const SETTINGS_FILE = '/root/.dsh/polza/settings.json'
export const POLZA_RUB_KEY = `polza/${MODEL}`
// Доли типичного агентского запроса DSH: system prompt (uncached), cache-read, output.
export const PRICE_MIX = { prompt: 0.15, cacheRead: 0.6, completion: 0.25 }

/**
 * Уровни reasoning провайдера ровно как в polza-плагине (reasoningFromProvider +
 * declaredReasoningLevels): none → off, но только если reasoning.mandatory !== true.
 * reasoning_toggle=ignored/rejected НЕ делает reasoning обязательным — это важно:
 * scx-ai-gp (самый дешёвый) реально принимает none/off (проверено live 01.01.2027).
 */
export function providerLevels(p) {
  const caps = p?.capabilities ?? {}
  const listed = p?.reasoning?.supported_efforts
  const vals = listed?.length ? listed : (caps?.reasoning_effort?.values ?? [])
  const mandatory = p?.reasoning?.mandatory === true
  const set = new Set()
  for (const x of vals ?? []) {
    const v = String(x).toLowerCase()
    if (v === 'none' || v === 'off') {
      if (!mandatory) set.add('off')
    } else {
      set.add(v)
    }
  }
  return [...set]
}

function priceNum(v) {
  const n = Number(v)
  return Number.isFinite(n) && n >= 0 ? n : null
}

/** Нормализовать providers[] Polza в офферы с RUB/M и оценкой стоимости. */
export function providerOffers(modelInfo) {
  const out = []
  for (const p of modelInfo?.providers ?? []) {
    const name = String(p?.name ?? '').trim()
    if (!name) continue
    const pr = p?.pricing ?? {}
    const prompt = priceNum(pr.prompt_per_million)
    const completion = priceNum(pr.completion_per_million)
    const cacheRead = priceNum(pr.input_cache_read_per_million) ?? prompt
    if (prompt === null || completion === null) continue
    const score = prompt * PRICE_MIX.prompt + cacheRead * PRICE_MIX.cacheRead + completion * PRICE_MIX.completion
    out.push({
      name,
      prompt,
      cacheRead,
      completion,
      levels: providerLevels(p),
      score,
      top: false,
    })
  }
  const topName = modelInfo?.top_provider?.name
  for (const o of out) o.top = o.name === topName
  return out.sort((a, b) => a.score - b.score || a.prompt - b.prompt || a.name.localeCompare(b.name))
}

/**
 * Выбрать провайдера для AutoRouter: самый дешёвый, совместимый со всеми
 * уровнями, которые объявляет модель AutoRouter (off/low/medium/high).
 * @param {Array} offers - результат providerOffers()
 * @returns {{provider: string, offer: object, top_provider: string|null, candidates: Array, pin: string[]}}
 */
export function selectPolzaOffer(offers) {
  const need = ['off', 'low', 'medium', 'high']
  const usable = offers.filter((o) => need.every((level) => o.levels.includes(level)))
  if (usable.length === 0) throw new Error('Polza: нет провайдеров с reasoning off+low+medium+high')
  const offer = usable[0]
  const top = offers.find((o) => o.top) ?? null
  return {
    provider: offer.name,
    offer,
    top_provider: top?.name ?? null,
    pin: usable.map((o) => o.name),
    candidates: usable.map((o) => ({
      provider: o.name,
      prompt: o.prompt,
      cacheRead: o.cacheRead,
      completion: o.completion,
      levels: o.levels,
      score: Number(o.score.toFixed(6)),
      top: o.top,
    })),
  }
}

/** Собрать метаданные для /etc/x1o/model-prices.json. */
export function buildPriceMeta(modelInfo, { pinned = [], fetchedAt = new Date().toISOString(), source = MODEL_URL } = {}) {
  const offers = providerOffers(modelInfo)
  const selected = selectPolzaOffer(offers)
  const o = selected.offer
  return {
    rub: { input_miss: o.prompt, input_hit: o.cacheRead, output: o.completion },
    meta: {
      model: MODEL,
      provider: selected.provider,
      top_provider: selected.top_provider,
      effort: 'low',
      efforts: ['off', 'low', 'medium', 'high'],
      price_mix: PRICE_MIX,
      pinned: [...(pinned ?? [])],
      pin: selected.pin,
      fetched_at: fetchedAt,
      source,
      candidates: selected.candidates,
    },
  }
}

/** Обновить объект model-prices.json, сохранив остальные модели. */
export function mergePriceData(raw, { rub, meta }) {
  const next = structuredClone(raw ?? {})
  next.rub_models ??= {}
  next.rub_models[POLZA_RUB_KEY] = rub
  next.polza = meta
  return next
}

export async function fetchModelInfo(url = MODEL_URL, fetchImpl = fetch) {
  const res = await fetchImpl(url, {
    headers: { accept: 'application/json', 'user-agent': 'x1o-autorouter-price-sync/1.0' },
    signal: AbortSignal.timeout(20_000),
  })
  if (!res.ok) throw new Error(`Polza ${url}: HTTP ${res.status}`)
  const data = await res.json()
  if (!data || !Array.isArray(data.providers)) throw new Error(`Polza ${url}: нет providers[] в ответе`)
  return data
}

function readJson(file, fallback = null) {
  try { return JSON.parse(readFileSync(file, 'utf8')) } catch { return fallback }
}

async function main(argv = process.argv.slice(2)) {
  const arg = (name) => {
    const i = argv.indexOf(name)
    return i >= 0 ? argv[i + 1] : undefined
  }
  const write = argv.includes('--write')
  const priceFile = arg('--file') || DEFAULT_PRICE_FILE
  const url = arg('--url') || MODEL_URL
  const settings = readJson(SETTINGS_FILE, {}) ?? {}
  const pinned = settings?.modelProviders?.[MODEL] ?? []
  const modelInfo = await fetchModelInfo(url)
  const { rub, meta } = buildPriceMeta(modelInfo, { pinned, source: url })
  const raw = readJson(priceFile, { rub_models: {} }) ?? { rub_models: {} }
  const next = mergePriceData(raw, { rub, meta })
  console.log(`polza ${MODEL}: provider=${meta.provider} top=${meta.top_provider ?? '-'} pinned=[${pinned.join(', ')}] pin=[${meta.pin.join(', ')}]`)
  console.log(`  RUB/M: prompt=${rub.input_miss} cacheRead=${rub.input_hit} completion=${rub.output} (fetched ${meta.fetched_at})`)
  if (meta.candidates.length > 1) {
    console.log(`  candidates: ${meta.candidates.map((c) => `${c.provider}:${c.score}`).join(' ')}`)
  }
  if (meta.top_provider && meta.provider !== meta.top_provider) {
    console.log(`  note: top_provider=${meta.top_provider} — минимальная «от» цена; выбран ${meta.provider} (совместим с off+low+medium+high)`)
  }
  if (write) {
    const tmp = `${priceFile}.tmp-${process.pid}`
    writeFileSync(tmp, JSON.stringify(next, null, 2) + '\n', { mode: 0o644 })
    renameSync(tmp, priceFile)
    console.log(`  записано: ${priceFile}`)
  } else {
    console.log('  dry-run (добавьте --write для записи)')
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((err) => {
    console.error(`sync-polza-price: ${err?.message ?? err}`)
    process.exit(1)
  })
}
