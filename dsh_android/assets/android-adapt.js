/*
 * DSH Android adaptation layer.
 * Внедряется в страницу из MainActivity (onPageCommitVisible / onPageFinished).
 * Задача слоя — довести веб-интерфейс до состояния нативного мобильного приложения
 * на складном экране: корректный viewport, отключённый «desktop»-скроллбар,
 * увеличенные зоны нажатия у мелких кнопок и передача темы в системные бары.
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

  /* ------------------------------------------------ 1. viewport ---------- */
  var meta = doc.querySelector('meta[name="viewport"]');
  if (!meta) {
    meta = doc.createElement('meta');
    meta.setAttribute('name', 'viewport');
    head.appendChild(meta);
  }
  meta.setAttribute('content',
    'width=device-width, initial-scale=1, minimum-scale=1, maximum-scale=5, ' +
    'user-scalable=yes, viewport-fit=cover, interactive-widget=resizes-content');

  /* ------------------------------------------------ 2. стили ------------- */
  var css = [
    /* мобильная типографика: без «раздувания» текста и двойного тапа */
    'html.dsh-android, html.dsh-android body { -webkit-text-size-adjust: 100% !important; text-size-adjust: 100% !important; }',
    'html.dsh-android { overscroll-behavior: none; }',
    'html.dsh-android body { -webkit-tap-highlight-color: transparent; overscroll-behavior-y: contain; }',
    /* на тач-экране полосы прокрутки только мешают */
    'html.dsh-android ::-webkit-scrollbar { width: 0 !important; height: 0 !important; }',
    'html.dsh-android * { scrollbar-width: none; }',
    /* увеличенная зона нажатия: рисуем невидимый слой поверх мелкой кнопки,
       не меняя её геометрию и не сдвигая соседей */
    'html.dsh-android .dsh-hit { position: relative !important; }',
    'html.dsh-android .dsh-hit::after { content: ""; position: absolute; inset: -6px; ' +
      'border-radius: inherit; pointer-events: auto; }',
    /* при активном вводе страница не должна «прыгать» под клавиатуру */
    'html.dsh-android.dsh-keyboard body { overflow: hidden; }',
    /* на широком (внутреннем) экране строки не растягиваются на всю ширину */
    'html.dsh-android.dsh-wide [contenteditable="true"], html.dsh-android.dsh-wide textarea { max-width: 100%; }'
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
  var MIN = 40;          /* целевой размер, dp */
  var INFLATE_MAX = 44;  /* не трогаем кнопки крупнее этого */

  function useful(el) {
    if (!el || el.nodeType !== 1) return false;
    var tag = el.tagName;
    if (tag !== 'BUTTON' && tag !== 'A' && el.getAttribute('role') !== 'button') return false;
    return true;
  }

  function inflate(el) {
    if (el.dataset && el.dataset.dshHit) return;
    var r = el.getBoundingClientRect();
    if (r.width < 1 || r.height < 1) return;          /* скрытые — пропускаем */
    if (r.width >= MIN && r.height >= MIN) return;    /* уже достаточно крупная */
    if (r.width > INFLATE_MAX || r.height > INFLATE_MAX) return;
    var cs = getComputedStyle(el);
    if (cs.overflow !== 'visible') return;            /* ::after обрежется */
    if (cs.position === 'static') el.style.position = 'relative';
    try {
      if (getComputedStyle(el, '::after').content !== 'none') return;  /* слой занят */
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
  function scheduleScan() {
    if (pending) return;
    pending = setTimeout(function () {
      pending = null;
      scan(doc);
      reportTheme();
    }, 350);
  }

  var mo = window.MutationObserver ? new MutationObserver(scheduleScan) : null;
  if (mo) {
    mo.observe(de, { childList: true, subtree: true });
  }
  window.addEventListener('resize', scheduleScan, { passive: true });

  /* ------------------------------------------------ 4. тема -------------- */
  function parseRgb(color) {
    var m = /rgba?\(([^)]+)\)/.exec(color || '');
    if (!m) return null;
    var p = m[1].split(',').map(function (s) { return parseFloat(s); });
    if (p.length < 3) return null;
    if (p.length > 3 && p[3] === 0) return null;   /* прозрачный фон */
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
    if (!window.DshAndroid || !window.DshAndroid.setTheme) return;
    var bg = null;
    var nodes = [doc.body, de];
    for (var i = 0; i < nodes.length && !bg; i++) {
      if (!nodes[i]) continue;
      var c = getComputedStyle(nodes[i]).backgroundColor;
      bg = parseRgb(c);
    }
    if (!bg) return;
    var color = hex(bg);
    var lum = (0.2126 * bg[0] + 0.7152 * bg[1] + 0.0722 * bg[2]) / 255;
    var dark = lum < 0.5;
    var key = color + (dark ? 'd' : 'l');
    if (key === lastTheme) return;
    lastTheme = key;
    try { window.DshAndroid.setTheme(color, dark); } catch (e) {}
  }

  /* ------------------------------------------------ 5. геометрия --------- */
  function reportSize() {
    var w = de.clientWidth || window.innerWidth;
    de.classList.toggle('dsh-wide', w >= 600);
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

  /* ------------------------------------------------ 6. запуск ------------- */
  window.__dshAndroidAdapt = {
    rescan: function () { scan(doc); reportTheme(); reportSize(); },
    version: '1.0.0'
  };

  scan(doc);
  reportTheme();
  reportSize();
  onViewportChange();

  /* SPA перерисовывает интерфейс — периодически досматриваем новые кнопки */
  var ticks = 0;
  var timer = setInterval(function () {
    scan(doc);
    reportTheme();
    if (++ticks > 60) clearInterval(timer);
  }, 1000);
  setTimeout(function () { clearInterval(timer); }, 65000);
})();
