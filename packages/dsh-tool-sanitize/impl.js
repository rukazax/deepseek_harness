/**
 * dsh-tool-sanitize — вырезает NUL (\u0000) из результатов инструментов.
 *
 * Зачем: Polza (OpenAI-совместимый шлюз) отвечает HTTP 400 INVALID_REQUEST
 * («Некорректный запрос») на tool-сообщение, содержащее NUL, даже один.
 * NUL попадает в tool/result из вывода бинарных/лог-файлов (tail лога с
 * NUL-паддингом, дампы) и оседает в журнале сессии: каждый следующий запрос
 * падает, пока сессию не починят вручную. Проверено 01.01.2027: tool-сообщение
 * с 2 NUL → 400; без NUL → 200; прочие управляющие символы (ANSI, \t, \n, \r,
 * \x01, \x0b, \x1f, \x7f) провайдер принимает.
 *
 * Сидит на waterfall `tools/post-execute` с prepend: сначала даёт отработать
 * остальным политикам (spill и т.п.), затем чистит финальный content.
 * Режим `strip`: 'nul' (по умолчанию) — только NUL; 'control' — все C0, кроме
 * \t \n \r.
 */

const NUL = /\u0000/g
const CONTROL = /[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g

function sanitizeBlocks(content, re) {
  let changed = false
  const out = content.map((block) => {
    if (block && block.type === 'text' && typeof block.text === 'string' && re.test(block.text)) {
      re.lastIndex = 0
      changed = true
      return { ...block, text: block.text.replace(re, '') }
    }
    return block
  })
  return changed ? out : null
}

function sanitizeContexts(contexts, re) {
  if (!Array.isArray(contexts) || contexts.length === 0) return null
  let changed = false
  const out = contexts.map((msg) => {
    if (!msg || !Array.isArray(msg.content)) return msg
    const cleaned = sanitizeBlocks(msg.content, re)
    if (cleaned === null) return msg
    changed = true
    return { ...msg, content: cleaned }
  })
  return changed ? out : null
}

export async function apply(ctx, config = {}) {
  const mode = config.strip === 'control' ? 'control' : 'nul'
  const re = mode === 'control' ? CONTROL : NUL
  ctx.on('tools/post-execute', async (exec, result, next) => {
    try {
      const decision = await next()
      if (!decision || decision.kind !== 'accept') return decision
      if (Object.hasOwn(decision, 'value')) return decision
      const content = decision.content ?? result?.content
      let changed = false
      const patch = {}
      if (Array.isArray(content)) {
        const cleaned = sanitizeBlocks(content, re)
        if (cleaned !== null) {
          patch.content = cleaned
          changed = true
        }
      }
      const cleanedCtx = sanitizeContexts(decision.additionalContexts, re)
      if (cleanedCtx !== null) {
        patch.additionalContexts = cleanedCtx
        changed = true
      }
      if (!changed) return decision
      ctx.logger?.info?.(`tool-sanitize: stripped ${mode} chars from "${exec?.name}" result (session ${exec?.agent?.session?.id ?? '?'})`)
      return { ...decision, ...patch }
    } catch (error) {
      ctx.logger?.warn?.(`tool-sanitize: error: ${String(error)}`)
      return next()
    }
  }, { prepend: true })
  ctx.logger?.info?.(`tool-sanitize: mounted (strip=${mode})`)
}
