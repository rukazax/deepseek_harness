/**
 * Клиентская часть AutoRouter-Polz: иконка модели в области выбора модели.
 * Текст «AutoRouter-Polz» (бейдж) и имя текущей модели приходят из каталога
 * провайдера `autorouter-polza`; здесь — динамическая иконка провайдера
 * текущей модели (через CDN-прокси плагина Пользы) с запасным знаком.
 */
window.__ModuleLoader__.load({
  id: '@local/dsh-autorouter-polza',
  factory() {
    const FALLBACK = `url("data:image/svg+xml,${encodeURIComponent(
      '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 36 36">' +
      '<g fill="#000"><path d="M14.47 0c-.84 0-1.52.68-1.52 1.52v4.3c0 .41.17.81.47 1.1l3.53 3.37c.59.56 1.51.56 2.09 0l3.54-3.37c.3-.29.47-.68.47-1.1V1.52C23.05.68 22.37 0 21.54 0h-7.07z"/>' +
      '<path d="M2.77 7.77c-.59.59-.59 1.55 0 2.14l3.04 3.04c.29.29.69.45 1.11.44l4.88-.12c.81-.02 1.46-.67 1.48-1.48l.12-4.88c.01-.41-.15-.81-.44-1.11L9.91 2.77c-.59-.59-1.55-.59-2.14 0L2.77 7.77z"/>' +
      '<path d="M0 21.54c0 .84.68 1.52 1.52 1.52h4.3c.41 0 .81-.17 1.1-.47l3.37-3.54c.56-.59.56-1.51 0-2.09l-3.37-3.53c-.29-.3-.68-.47-1.1-.47H1.52C.68 12.95 0 13.63 0 14.47v7.07z"/>' +
      '<path d="M7.77 33.23c.59.59 1.55.59 2.14 0l3.04-3.04c.29-.29.45-.69.44-1.11l-.12-4.88c-.02-.81-.67-1.46-1.48-1.48l-4.88-.12c-.41-.01-.81.15-1.11.44l-3.04 3.04c-.59.59-.59 1.55 0 2.14l5 5z"/>' +
      '<path d="M21.54 36c.84 0 1.52-.68 1.52-1.52v-4.3c0-.41-.17-.81-.47-1.1l-3.54-3.37c-.59-.56-1.51-.56-2.09 0l-3.54 3.37c-.3.29-.47.68-.47 1.1v4.3c0 .84.68 1.52 1.52 1.52h7.07z"/>' +
      '<path d="M33.23 28.23c.59-.59.59-1.55 0-2.14l-3.04-3.04c-.29-.29-.69-.45-1.11-.44l-4.88.12c-.81.02-1.46.67-1.48 1.48l-.12 4.88c-.01.41.15.81.44 1.11l3.04 3.04c.59.59 1.55.59 2.14 0l5-5z"/>' +
      '<path d="M36 14.47c0-.84-.68-1.52-1.52-1.52h-4.3c-.4 0-.79.16-1.08.45l-3.37 3.54c-.56.59-.56 1.51 0 2.09l3.37 3.54c.29.3.69.47 1.1.47h4.3c.84 0 1.52-.68 1.52-1.52v-7.07z"/>' +
      '<path d="M13.44 18.01a4.57 4.57 0 1 1 9.14 0 4.57 4.57 0 0 1-9.14 0z"/></g></svg>'
    )}")`

    const STYLE_ID = 'autorouter-polza/icon.css'
    return {
      inject: [],
      apply(ctx) {
        ctx.effect(() => {
          const style = document.createElement('style')
          style.dataset.plugin = '@local/dsh-autorouter-polza'
          style.dataset.pluginCss = STYLE_ID
          document.head.append(style)
          let alive = true
          let current = ''
          const baseSelector = '[data-provider-id="autorouter-polza"][data-model-id="auto"]'
          const setMask = (slug) => {
            if (!alive) return
            const low = (slug || '').toString().trim().toLowerCase()
            if (low === current) return
            current = low
            const paint = (mask) => {
              if (!alive || current !== low) return
              style.textContent = [
                `${baseSelector}{display:inline-flex;align-items:center;gap:6px}`,
                `${baseSelector}::before{content:"";flex:none;width:14px;height:14px;background:currentColor;` +
                  `-webkit-mask:${mask} center/contain no-repeat;mask:${mask} center/contain no-repeat}`,
              ].join('\n')
            }
            paint(FALLBACK)
            if (low.length === 0) return
            // Проверяем, что прокси иконок Пользы реально отвечает; иначе остаётся
            // встроенный знак (например, если плагин Пользы выключен).
            const iconUrl = new URL(`api/polza/icon?slug=${encodeURIComponent(low)}`, document.baseURI).href
            fetch(iconUrl, { credentials: 'same-origin', cache: 'force-cache' })
              .then((res) => { if (res.ok) paint(`url("${iconUrl}")`) })
              .catch(() => {})
          }
          const load = async () => {
            try {
              const res = await fetch(new URL('api/autorouter-polza/state', document.baseURI).href, {
                credentials: 'same-origin',
                cache: 'no-store',
                headers: { accept: 'application/json' },
              })
              if (!res.ok) { setMask(''); return }
              const data = await res.json()
              setMask(data && typeof data.iconSlug === 'string' ? data.iconSlug : '')
            } catch {
              setMask('')
            }
          }
          const timer = setInterval(load, 2500)
          timer.unref?.()
          const onVisible = () => { if (document.visibilityState === 'visible') load() }
          document.addEventListener('visibilitychange', onVisible)
          load()
          return () => {
            alive = false
            clearInterval(timer)
            document.removeEventListener('visibilitychange', onVisible)
            style.remove()
          }
        }, 'autorouter-polza: model icon css')
      },
    }
  },
})
