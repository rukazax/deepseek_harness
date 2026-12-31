// Простой тест: имитируем waterfall tools/post-execute и проверяем, что NUL вырезан.
import assert from 'node:assert/strict'
import { apply } from './impl.js'

const handlers = []
const ctx = {
  logger: { info() {}, warn() {} },
  on(event, fn, opts) { handlers.push({ event, fn, opts }) },
}
await apply(ctx, { strip: 'nul' })
assert.equal(handlers.length, 1)
assert.equal(handlers[0].event, 'tools/post-execute')
assert.equal(handlers[0].opts?.prepend, true)

const exec = { name: 'bash', agent: { session: { id: 's1' } } }
const next = async () => ({ kind: 'accept' })

// 1) NUL в text-блоке → вырезан
let r = await handlers[0].fn(exec, { content: [{ type: 'text', text: 'A\u0000B\u0000C' }] }, next)
assert.equal(r.kind, 'accept')
assert.equal(r.content[0].text, 'ABC')

// 2) без NUL → решение не меняется (тот же объект)
const d2 = { kind: 'accept', content: [{ type: 'text', text: 'ok' }] }
r = await handlers[0].fn(exec, { content: d2.content }, async () => d2)
assert.equal(r, d2)

// 3) additionalContexts тоже чистится
r = await handlers[0].fn(exec, { content: [{ type: 'text', text: 'x' }] }, async () => ({
  kind: 'accept', content: [{ type: 'text', text: 'x' }],
  additionalContexts: [{ role: 'user', content: [{ type: 'text', text: 'q\u0000q' }] }],
}))
assert.equal(r.additionalContexts[0].content[0].text, 'qq')

// 4) reject не трогаем
const d4 = { kind: 'block', feedback: 'no' }
r = await handlers[0].fn(exec, { content: [] }, async () => d4)
assert.equal(r, d4)

// 5) decision с value не трогаем
const d5 = { kind: 'accept', value: 42, content: [{ type: 'text', text: 'v\u0000' }] }
r = await handlers[0].fn(exec, { content: [] }, async () => d5)
assert.equal(r, d5)

console.log('test-sanitize: 5/5 ok')
