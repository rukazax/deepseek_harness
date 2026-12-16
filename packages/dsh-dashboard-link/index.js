/**
 * Хост-часть: отдаёт баланс DeepSeek API для чипа в боковой панели.
 * GET <base>/x1o-balance → {ok, currency, topped_up, total, granted, at}
 */
import { mkdirSync, readdirSync, readFileSync, renameSync, statSync, writeFileSync } from 'node:fs'
import os from 'node:os'

export const name = '@local/dsh-dashboard-link'
export const inject = ['webServer', 'sessionController']

const CACHE = { at: 0, data: null }
const TTL = 60_000

function apiKey() {
  try {
    const txt = readFileSync('/run/x1o/secrets.env', 'utf8')
    for (const line of txt.split('\n')) {
      if (line.startsWith('DEEPSEEK_API_KEY=')) return line.slice('DEEPSEEK_API_KEY='.length).trim()
    }
  } catch { /* нет файла — ключа нет */ }
  return ''
}

async function balance() {
  const now = Date.now()
  if (CACHE.data && now - CACHE.at < TTL) return CACHE.data
  const key = apiKey()
  if (!key) return { ok: false, error: 'нет DEEPSEEK_API_KEY' }
  try {
    const r = await fetch('https://api.deepseek.com/user/balance', {
      headers: { Authorization: `Bearer ${key}`, Accept: 'application/json' },
      signal: AbortSignal.timeout(15000),
    })
    const j = await r.json()
    const info = (j.balance_infos ?? [])[0] ?? {}
    const out = {
      ok: true,
      available: Boolean(j.is_available),
      currency: info.currency ?? 'CNY',
      topped_up: info.topped_up_balance ?? null,
      granted: info.granted_balance ?? null,
      total: info.total_balance ?? null,
      at: Math.floor(now / 1000),
    }
    CACHE.at = now
    CACHE.data = out
    return out
  } catch (e) {
    return { ok: false, error: String(e?.message ?? e).slice(0, 200) }
  }
}


async function desktopUrl() {
  try {
    const tok = readFileSync('/etc/x1o-auth/browser-token', 'utf8').trim()
    if (tok) return `/_auth/auto?k=${encodeURIComponent(tok)}&next=/browser/`
  } catch { /* нет токена — ведём на обычный вход */ }
  return '/browser/'
}


function loadInfo() {
  try {
    const parts = readFileSync('/proc/loadavg', 'utf8').trim().split(/\s+/)
    const load1 = parseFloat(parts[0])
    const cores = (os.cpus() || []).length || 1
    const pct = Math.round((load1 / cores) * 100)
    const level = pct >= 100 ? 'crit' : pct >= 80 ? 'warn' : 'ok'
    return { ok: true, load1, cores, pct, level, at: new Date().toISOString() }
  } catch (e) {
    return { ok: false, error: String(e && e.message || e).slice(0, 120) }
  }
}

function sendJson(res, code, obj) {
  const body = JSON.stringify(obj)
  res.writeHead(code, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' })
  res.end(body)
}

// ===== 16.12.2026: «прочитано» для подсветки сессий в сайдбаре (переживает перезагрузку) =====
// seen[id] = updatedAt сессии, который владелец уже видел/открыл. Сессия с updatedAt > seen
// и не running = «выполнила действие, а вы её не открывали» (зелёный). running = синий.
// Хранится на сервере, поэтому цвета переживают перезагрузку страницы/приложения и общие
// для всех клиентов (телефон + веб). Файл: /var/lib/x1o-dsh-session-highlight/seen.json.
const SESSION_STATE_DIR = '/var/lib/x1o-dsh-session-highlight'
const SESSION_STATE_FILE = SESSION_STATE_DIR + '/seen.json'
const SESSION_ID_RE = /^[A-Za-z0-9_.:-]{1,140}$/

function loadState() {
  try {
    const j = JSON.parse(readFileSync(SESSION_STATE_FILE, 'utf8'))
    if (j && typeof j === 'object') {
      return {
        seen: (j.seen && typeof j.seen === 'object') ? j.seen : null,
        wait: (j.wait && typeof j.wait === 'object') ? j.wait : {},
        version: Number(j.version) || 0,
      }
    }
  } catch { /* первый запуск / нет файла */ }
  return { seen: null, wait: {}, version: 0 }
}

function saveState(seen, wait, version = 2) {
  try {
    mkdirSync(SESSION_STATE_DIR, { recursive: true })
    const tmp = SESSION_STATE_FILE + '.tmp'
    writeFileSync(tmp, JSON.stringify({ version, updatedAt: new Date().toISOString(), seen, wait: wait || {} }, null, 0), 'utf8')
    renameSync(tmp, SESSION_STATE_FILE)
    return true
  } catch { return false }
}

// Время последней активности сессии = mtime файла транскрипта (session.v4.*) в
// /root/.dsh/sessions/--<cwd с / → ->--/<sessionId>/; надёжнее, чем updatedAt
// (updatedAt = lastPromptAt, т.е. время последнего ПОЛЬЗОВАТЕЛЬСКОГО сообщения, и не
// меняется, когда агент доработал и завершил ход). Именно activityAt сравнивается с seen.
function transcriptDir(id, cwd) {
  if (!cwd) return null
  const enc = '--' + String(cwd).replace(/^\/+|\/+$/g, '').replace(/\//g, '-') + '--'
  return '/root/.dsh/sessions/' + enc + '/' + id
}

function transcriptMtime(id, cwd) {
  try {
    const dir = transcriptDir(id, cwd)
    if (!dir) return 0
    let m = 0
    for (const f of readdirSync(dir)) {
      if (!f.startsWith('session.v')) continue
      const t = statSync(dir + '/' + f).mtimeMs
      if (t > m) m = t
    }
    return Math.round(m)
  } catch { return 0 }
}

function readBody(req, limit) {
  return new Promise((resolve, reject) => {
    let n = 0
    const chunks = []
    req.on('data', (c) => {
      n += c.length
      if (n > limit) { reject(new Error('too large')); try { req.destroy() } catch { /* ignore */ } return }
      chunks.push(c)
    })
    req.on('end', () => resolve(Buffer.concat(chunks).toString('utf8')))
    req.on('error', reject)
  })
}

/** Сводка сессий для клиента: id, updatedAt (время последнего durable-сообщения), running, blank. */
async function sessionStates(ctx) {
  const { items } = await ctx.sessionController.list({}, AbortSignal.timeout(10000))
  return (items || [])
    .filter((s) => s && s.origin !== 'subagent')
    .map((s) => {
      const promptAt = Number(s.updatedAt) || 0
      const activityAt = Math.max(promptAt, transcriptMtime(s.sessionId, s.cwd))
      return { id: s.sessionId, updatedAt: promptAt, activityAt, running: !!s.running, blank: !!s.blank }
    })
}

export function apply(ctx) {
  ctx.effect(() => ctx.webServer.register({
    kind: 'prefix',
    auth: 'anonymous',
    path: '/x1o-balance',
    handler: async (req, res) => {
      const url = new URL(String(req.url ?? '/'), 'http://127.0.0.1')
      if (req.method !== 'GET') return sendJson(res, 405, { ok: false, error: 'method not allowed' })
      const rest = url.pathname.replace(/^\/x1o-balance/, '')
      if (rest !== '' && rest !== '/') return sendJson(res, 404, { ok: false })
      return sendJson(res, 200, await balance())
    },
  }))

  ctx.effect(() => ctx.webServer.register({
    kind: 'prefix',
    auth: 'anonymous',
    path: '/x1o-desktop',
    handler: async (req, res) => {
      if (req.method !== 'GET') return sendJson(res, 405, { ok: false, error: 'method not allowed' })
      return sendJson(res, 200, { ok: true, url: await desktopUrl() })
    },
  }))

  ctx.effect(() => ctx.webServer.register({
    kind: 'prefix',
    auth: 'anonymous',
    path: '/x1o-load',
    handler: async (req, res) => {
      if (req.method !== 'GET') return sendJson(res, 405, { ok: false, error: 'method not allowed' })
      return sendJson(res, 200, loadInfo())
    },
  }))

  // GET  /x1o-session-states       → {ok, at, sessions:[{id,updatedAt,running,blank}], seen: {id:updatedAt}|null}
  // POST /x1o-session-states/seen  → {id, updatedAt} | {seen:{id:updatedAt,...}} — отметить открытым/прочитанным
  ctx.effect(() => ctx.webServer.register({
    kind: 'prefix',
    auth: 'anonymous',
    path: '/x1o-session-states',
    handler: async (req, res) => {
      const url = new URL(String(req.url ?? '/'), 'http://127.0.0.1')
      const rest = url.pathname.replace(/^\/x1o-session-states/, '')
      if (req.method === 'GET' && (rest === '' || rest === '/')) {
        try {
          const sessions = await sessionStates(ctx)
          const st = loadState()
          let { seen, wait } = st
          const present = new Set(sessions.map((s) => s.id))
          let changed = false
          // seen НЕ чистим по отсутствующим: сессия может временно не попасть в список
          // (архив/скрытие), а при возврате не должна ложно стать «непрочитанной». Только
          // аварийное ограничение размера.
          if (seen && Object.keys(seen).length > 5000) {
            for (const id of Object.keys(seen)) {
              if (!present.has(id)) { delete seen[id]; changed = true }
            }
          }
          // wait — только для существующих сессий (ушедшие ожидания не нужны)
          for (const id of Object.keys(wait)) {
            if (!present.has(id)) { delete wait[id]; changed = true }
          }
          if (changed) saveState(seen, wait, st.version)
          // migrate=true: файл старого формата (v1), где seen хранил lastPromptAt; клиент один раз
          // поднимет seen до activityAt для всех, КРОМЕ строк, которые сейчас done (их не трогаем).
          return sendJson(res, 200, { ok: true, at: Date.now(), sessions, seen, wait, migrate: !!(seen && st.version < 2), version: st.version })
        } catch (e) {
          return sendJson(res, 200, { ok: false, at: Date.now(), error: String((e && e.message) || e).slice(0, 200) })
        }
      }
      if (req.method === 'POST' && (rest === '/seen' || rest === '/seen/')) {
        let payload
        try { payload = JSON.parse(await readBody(req, 2_000_000)) } catch { return sendJson(res, 400, { ok: false, error: 'bad body' }) }
        const st = loadState()
        const seen = st.seen || {}
        const wait = st.wait || {}
        const touches = []
        if (payload && payload.seen && typeof payload.seen === 'object') {
          for (const [id, ts] of Object.entries(payload.seen)) touches.push([id, ts, false])
        }
        if (payload && typeof payload.id === 'string') touches.push([payload.id, payload.updatedAt, true])
        let changed = false
        for (const [id, ts, opened] of touches) {
          if (!SESSION_ID_RE.test(String(id))) continue
          const n = Number(ts)
          if (!Number.isFinite(n) || n < 0) continue
          const v = Math.floor(n)
          if ((seen[id] || 0) < v) { seen[id] = v; changed = true }
          // открытие сессии снимает и ожидание (янтарный): владелец её увидел
          if (opened && wait[id]) { delete wait[id]; changed = true }
        }
        const nextVersion = (payload && payload.migrate) || !st.seen ? 2 : (st.version || 0)
        if ((changed || nextVersion !== st.version) && !saveState(seen, wait, nextVersion)) return sendJson(res, 500, { ok: false, error: 'save failed' })
        return sendJson(res, 200, { ok: true, changed, seen, wait, migrate: false, version: nextVersion })
      }
      if (req.method === 'POST' && (rest === '/wait' || rest === '/wait/')) {
        let payload
        try { payload = JSON.parse(await readBody(req, 200_000)) } catch { return sendJson(res, 400, { ok: false, error: 'bad body' }) }
        const id = payload && typeof payload.id === 'string' ? payload.id : ''
        if (!SESSION_ID_RE.test(id)) return sendJson(res, 400, { ok: false, error: 'bad id' })
        const st = loadState()
        const seen = st.seen || {}
        const wait = st.wait || {}
        let changed = false
        if (payload.waiting) {
          if (!wait[id]) { wait[id] = Date.now(); changed = true }
        } else if (wait[id]) { delete wait[id]; changed = true }
        if (changed && !saveState(seen, wait, st.version)) return sendJson(res, 500, { ok: false, error: 'save failed' })
        return sendJson(res, 200, { ok: true, changed, wait })
      }
      return sendJson(res, 404, { ok: false, error: 'not found' })
    },
  }))
}
