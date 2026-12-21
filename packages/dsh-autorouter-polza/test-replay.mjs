import assert from 'node:assert/strict'
import { rewriteReplayMessages } from './lib/replay.js'

const provider = 'autorouter-polza'
const model = 'auto'
const assistant = (actualModel, extra = {}) => ({
  role: 'assistant',
  content: [{ type: 'text', text: 'ok' }],
  source: {
    kind: 'model',
    provider,
    model,
    replayState: {
      response: { kind: 'pi-ai', version: 2, provider, model: actualModel, api: 'openai-completions' },
      blocks: [{ type: 'text' }],
    },
    ...extra,
  },
})
const user = { role: 'user', content: [{ type: 'text', text: 'hi' }] }

// Тот же фактический маршрут: response.model нормализуется к auto, replay сохраняется.
let messages = [user, assistant('deepseek/deepseek-v4.1-flash-1214')]
const original = JSON.stringify(messages)
let rewritten = rewriteReplayMessages(messages, { provider, model, targetModelId: 'deepseek/deepseek-v4.1-flash-1214' })
assert.equal(rewritten[1].source.replayState.response.model, 'auto')
assert.equal(rewritten[1].source.replayState.response.provider, provider)
assert.equal(rewritten[1].source.replayState.blocks.length, 1)
assert.equal(JSON.stringify(messages), original, 'исходные сообщения не мутируются')
assert.notEqual(rewritten[1], messages[1])

// Другая фактическая модель: replay-метаданные убираются для этого запроса.
rewritten = rewriteReplayMessages(messages, { provider, model, targetModelId: 'qwen/qwen4-35b-a3b' })
assert.equal(rewritten[1].source.replayState, undefined)
assert.equal(rewritten[1].source.provider, provider)
assert.equal(rewritten[1].content[0].text, 'ok')
assert.ok(messages[1].source.replayState, 'исходное сообщение не изменено')

// Чужие провайдеры/модели и не-assistant не трогаем.
const foreign = { role: 'assistant', content: [], source: { provider: 'polza', model: 'other', replayState: { kind: 'pi-ai', response: { provider: 'polza', model: 'other' } } } }
assert.equal(rewriteReplayMessages([user, foreign], { provider, model, targetModelId: 'x' })[1], foreign)
assert.equal(rewriteReplayMessages([user], { provider, model, targetModelId: 'x' })[0], user)

// Нет replayState — сообщение возвращается как есть.
const plain = { role: 'assistant', content: [], source: { provider, model } }
assert.equal(rewriteReplayMessages([plain], { provider, model, targetModelId: 'x' })[0], plain)

console.log('ALL replay tests OK')
