/**
 * Стабильная точка монтирования для dsh-tool-sanitize.
 *
 * Лоадер импортирует модуль плагина один раз на процесс, поэтому правка
 * impl.js действует после рестарта или перемонтирования (касание
 * cordis.patch.yml). Шим переимпортирует реализацию с уникальным query.
 */

export const name = 'tool-sanitize'

export async function apply(ctx, config) {
  const url = new URL('./impl.js', import.meta.url)
  url.search = `?t=${Date.now()}`
  const impl = await import(url.href)
  return impl.apply(ctx, config)
}
