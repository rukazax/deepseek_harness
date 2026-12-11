/*
 * DSH Android adaptation layer.
 * Внедряется в страницу из MainActivity (onPageCommitVisible / onPageFinished).
 *
 * Что делает:
 *  1. viewport-fit=cover без потолка масштабирования — палец/системный шрифт не упираются в лимит;
 *  2. отключает «desktop»-покрутку: полосы прокрутки, «резинку», авто-зум текста;
 *  3. расширяет зоны нажатия мелких кнопок невидимым ::after;
 *  4. пробрасывает системную тему в страницу: если WebView докладывает
 *     prefers-color-scheme неверно, DSH переключается вручную (только в режиме «системная»);
 *  5. чинит буфер обмена в обе стороны: navigator.clipboard → системный буфер через мост,
 *     потому что в WebView clipboard API часто запрещён (NotAllowedError).
 *
 * Файл идемпотентен: повторный вызов ничего не дублирует.
 */
(function () {
  'use strict';
  if (window.__dshAndroidAdapt) {
    try { window.__dshAndroidAdapt.rescan(); } catch (e) {}
    return;
  }

  var doc = document;
  var de = doc.documentElement;
  var head = doc.head || de;
  var bridge = window.DshAndroid;

  /* ------------------------------------------------ 1. viewport ---------- */
  var meta = doc.querySelector('meta[name="viewport"]');
  if (!meta) {
    meta = doc.createElement('meta');
    meta.setAttribute('name', 'viewport');
    head.appendChild(meta);
  }
  /* максимум не задаём: пинч-зум ограничивает только железо */
  meta.setAttribute('content',
    'width=device-width, initial-scale=1, viewport-fit=cover, ' +
    'interactive-widget=resizes-content');

  /* ------------------------------------------------ 2. стили ------------- */
  var css = [
    'html.dsh-android, html.dsh-android body { -webkit-text-size-adjust: 100% !important; text-size-adjust: 100% !important; }',
    'html.dsh-android { overscroll-behavior: none; }',
    'html.dsh-android body { -webkit-tap-highlight-color: transparent; overscroll-behavior-y: contain; }',
    'html.dsh-android ::-webkit-scrollbar { width: 0 !important; height: 0 !important; }',
    'html.dsh-android * { scrollbar-width: none; }',
    'html.dsh-android .dsh-hit::after { content: ""; position: absolute; inset: -6px; ' +
      'border-radius: inherit; pointer-events: auto; }',
    'html.dsh-android.dsh-keyboard body { overflow: hidden; }',
    'html.dsh-android.dsh-wide [contenteditable="true"], html.dsh-android.dsh-wide textarea { max-width: 100%; }',
    /* плашка «Артефакты» перекрывает чат на телефоне — в приложении она не нужна */
    'html.dsh-android .dsx-dock { display: none !important; }',
    /* «Рабочий стол» на телефоне: панель на весь viewport, VNC-кадр крупнее.
       Только контейнер панели, ничего внутри него не трогаем. */
    'html.dsh-android.dsh-desk-full .dd-wrap { position: fixed !important;' +
      ' inset: 0 !important; width: 100vw !important; height: 100vh !important;' +
      ' max-height: none !important; border-radius: 0 !important;' +
      ' z-index: 2147483000 !important; }',
    'html.dsh-android.dsh-desk-full .dd-wrap .dd-stage { flex: 1 1 auto !important; }'
  ].join('\n');

  var style = doc.getElementById('dsh-android-style');
  if (!style) {
    style = doc.createElement('style');
    style.id = 'dsh-android-style';
    head.appendChild(style);
  }
  style.textContent = css;
  de.classList.add('dsh-android');

  /* ------------------------------------------------ 3. зоны нажатия ------ */
  var MIN = 40;
  var INFLATE_MAX = 44;

  function inflate(el) {
    if (el.dataset && el.dataset.dshHit) return;
    var r = el.getBoundingClientRect();
    if (r.width < 1 || r.height < 1) return;
    if (r.width >= MIN && r.height >= MIN) return;
    if (r.width > INFLATE_MAX || r.height > INFLATE_MAX) return;
    var cs = getComputedStyle(el);
    if (cs.overflow !== 'visible') return;
    // absolute/fixed — не трогаем: раньше правило .dsh-hit{position:relative!important}
    // перебивало inline position:absolute, и кнопка через 1.5 с падала в обычный поток
    // (симптом «⟳ прыгает вниз» в панели «Рабочий стол»)
    if (cs.position === 'absolute' || cs.position === 'fixed') return;
    if (cs.position === 'static') el.style.position = 'relative';
    try {
      if (getComputedStyle(el, '::after').content !== 'none') return;
      if (getComputedStyle(el, '::before').content !== 'none') return;
    } catch (e) {
      return;
    }
    el.classList.add('dsh-hit');
    if (el.dataset) el.dataset.dshHit = '1';
  }

  function scan(root) {
    var scope = root && root.querySelectorAll ? root : doc;
    var list = scope.querySelectorAll('button, a[href], [role="button"]');
    for (var i = 0; i < list.length; i++) inflate(list[i]);
  }

  var pending = null;
  function runScan() {
    if (doc.hidden) return;                 // в фоне не жжём процессор
    scan(doc);
    reportTheme();
    syncNight();
  }
  function scheduleScan() {
    if (pending) return;
    pending = setTimeout(function () {
      pending = null;
      if (window.requestIdleCallback) requestIdleCallback(runScan, { timeout: 2000 });
      else runScan();
    }, 1500);
  }

  if (window.MutationObserver) {
    new MutationObserver(scheduleScan).observe(de, { childList: true, subtree: true });
  }
  window.addEventListener('resize', scheduleScan, { passive: true });

  /* ------------------------------------------------ 4. тема системы ------ */
  var nativeNight = null;

  function preferenceIsSystem() {
    var pref = de.dataset ? de.dataset.dsThemeSource : null;
    return !pref || pref === 'system' || pref === 'auto';
  }

  /* Если WebView докладывает схему неверно, включаем ночной набор DSH руками. */
  function syncNight() {
    if (nativeNight === null || !doc.body) return;
    if (!preferenceIsSystem()) return;            // выбран светлый/тёмный вручную — не мешаем
    var mq = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
    if (mq === nativeNight) return;               // среда уже совпадает с системой
    de.style.colorScheme = nativeNight ? 'dark' : 'light';
    if (nativeNight) doc.body.setAttribute('data-ds-dark-theme', '');
    else doc.body.removeAttribute('data-ds-dark-theme');
  }

  window.__dshSetDeskFull = function (on) {
    window.__dshDeskFull = !!on;
    reportSize();
  };

  window.__dshSetNight = function (night) {
    nativeNight = !!night;
    syncNight();
    reportTheme();
  };

  /* ------------------------------------------------ 5. буфер обмена ------ */
  function installClipboard() {
    if (!bridge || !bridge.copyText) return;
    var impl = {
      writeText: function (text) {
        return new Promise(function (resolve) {
          try { bridge.copyText(text == null ? '' : String(text)); } catch (e) {}
          resolve();
        });
      },
      readText: function () {
        return new Promise(function (resolve) {
          var text = '';
          try { text = bridge.readClipboard() || ''; } catch (e) {}
          resolve(text);
        });
      }
    };
    try {
      Object.defineProperty(navigator, 'clipboard', {
        value: impl, configurable: true, writable: true, enumerable: true
      });
      return;
    } catch (e) {}
    try {
      navigator.clipboard = impl;                 // старые WebView
    } catch (e2) {}
  }

  /* ------------------------------------------------ 5a. ссылки в Chrome ---- */
  /* Кнопка «Рабочий стол» в шапке DSH открывает /_auth/auto?…&next=/browser/ через
     window.open. Внутри WebView noVNC не поднимается (нет WebSocket-движка), поэтому
     такие ссылки сразу уводим в системный Chrome, не теряя адрес. */
  (function () {
    var nativeOpen = window.open;
    window.open = function (url) {
      try {
        if (url && bridge && bridge.openInBrowser) {
          var u = new URL(String(url), location.href);
          if (u.origin === location.origin && /^\/(browser|_auth)/i.test(u.pathname)) {
            bridge.openInBrowser(u.href);
            return null;
          }
        }
      } catch (e) {}
      return nativeOpen ? nativeOpen.apply(window, arguments) : null;
    };
  })();

  /* ------------------------------------------------ 6. тема/размер ------- */
  function parseRgb(color) {
    var m = /rgba?\(([^)]+)\)/.exec(color || '');
    if (!m) return null;
    var p = m[1].split(',').map(function (s) { return parseFloat(s); });
    if (p.length < 3) return null;
    if (p.length > 3 && p[3] === 0) return null;
    return p;
  }

  function hex(p) {
    return '#' + p.slice(0, 3).map(function (n) {
      var v = Math.max(0, Math.min(255, Math.round(n))).toString(16);
      return v.length === 1 ? '0' + v : v;
    }).join('');
  }

  var lastTheme = '';
  function reportTheme() {
    if (!bridge || !bridge.setTheme) return;
    var bg = null;
    var nodes = [doc.body, de];
    for (var i = 0; i < nodes.length && !bg; i++) {
      if (!nodes[i]) continue;
      bg = parseRgb(getComputedStyle(nodes[i]).backgroundColor);
    }
    if (!bg) return;
    var color = hex(bg);
    var lum = (0.2126 * bg[0] + 0.7152 * bg[1] + 0.0722 * bg[2]) / 255;
    var dark = lum < 0.5;
    var key = color + (dark ? 'd' : 'l');
    if (key === lastTheme) return;
    lastTheme = key;
    try { bridge.setTheme(color, dark); } catch (e) {}
  }

  function deskFullEnabled() {
    return window.__dshDeskFull !== false;
  }

  function reportSize() {
    var w = de.clientWidth || window.innerWidth;
    de.classList.toggle('dsh-wide', w >= 600);
    // на телефоне панель «Рабочий стол» разворачиваем на весь экран,
    // на широком экране (складка развёрнута, планшет) — оставляем как есть
    de.classList.toggle('dsh-desk-full', deskFullEnabled() && w < 900);
    de.style.setProperty('--dsh-w', w + 'px');
    de.style.setProperty('--dsh-h', (de.clientHeight || window.innerHeight) + 'px');
  }

  function onViewportChange() {
    var vv = window.visualViewport;
    if (!vv) return;
    var kb = window.innerHeight - vv.height > 120;
    de.classList.toggle('dsh-keyboard', kb);
  }

  window.addEventListener('resize', function () { reportSize(); onViewportChange(); }, { passive: true });
  if (window.visualViewport) {
    window.visualViewport.addEventListener('resize', onViewportChange, { passive: true });
    window.visualViewport.addEventListener('scroll', onViewportChange, { passive: true });
  }

  /* ------------------------------------------------ 7. запуск ------------- */
  window.__dshAndroidAdapt = {
    rescan: function () { scan(doc); reportTheme(); reportSize(); syncNight(); },
    clipboard: installClipboard,
    setNight: window.__dshSetNight,
    version: '1.3.0'
  };

  installClipboard();
  scan(doc);
  reportTheme();
  reportSize();
  onViewportChange();
  try { if (bridge && bridge.isNight) window.__dshSetNight(bridge.isNight()); } catch (e) {}

  var ticks = 0;
  var timer = setInterval(function () {
    ticks++;
    if (ticks > 40) { clearInterval(timer); return; }
    if (doc.hidden) return;
    scan(doc);
    reportTheme();
    syncNight();
  }, 1500);
})();
