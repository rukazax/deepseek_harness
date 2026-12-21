/**
 * Согласование replay-метаданных pi-ai с source модели `auto`.
 *
 * DSH сохраняет в assistant-сообщении source.provider/source.model из запроса
 * (autorouter-polza/auto), а PiAiAdapter пишет в replayState фактическую модель
 * (например deepseek/deepseek-v4.1-flash-1214). При следующем запросе проверка
 * PiAiAdapter требует совпадения response.model === source.model и иначе
 * выбрасывает весь replay (reasoning-подписи, tool-call metadata).
 *
 * Переписываем копию сообщений только для отправки в pi-ai:
 *  - тот же фактический провайдер и модель, что и в новом запросе → подменяем
 *    response.model на `auto`, чтобы проверка прошла;
 *  - другая фактическая модель/провайдер → убираем replayState (кэш и подписи
 *    другой модели к новому маршруту не относятся).
 * Исходные объекты сессии не мутируются.
 */
export function rewriteReplayMessages(messages, { provider, model, targetModelId }) {
  if (!Array.isArray(messages)) return messages
  let changed = false
  const out = messages.map((message) => {
    if (!message || message.role !== 'assistant') return message
    const source = message.source
    if (!source || source.provider !== provider || source.model !== model) return message
    const replayState = source.replayState
    const response = replayState && replayState.response
    // kind/version лежат внутри response (так их хранит и проверяет PiAiAdapter)
    if (!response || response.kind !== 'pi-ai' || response.version !== 2) return message
    changed = true
    const sameRoute = response.provider === provider && response.model === targetModelId
    if (sameRoute) {
      return {
        ...message,
        source: {
          ...source,
          replayState: {
            ...replayState,
            response: { ...replayState.response, model },
          },
        },
      }
    }
    const nextSource = { ...source }
    delete nextSource.replayState
    return { ...message, source: nextSource }
  })
  return changed ? out : messages
}
