window.__ModuleLoader__.load({
  id: '@local/dsh-dashboard-link',
  factory(require) {
    const React = require('react');
    const h = React.createElement;

    // Иконка «дашборд»: четыре плитки, цвет — currentColor (как иконки DSH)
    const ICON_PATH = [
      'M1.5 1.5h5.5v5.5H1.5z',
      'M9 1.5h5.5v3.2H9z',
      'M9 6.2h5.5v8.3H9z',
      'M1.5 8.7h5.5v5.8H1.5z',
    ];

    const style = `
      .x1o-dash-link{display:inline-flex;align-items:center;justify-content:center;
        flex:0 0 auto;width:32px;height:32px;padding:0;border-radius:8px;cursor:pointer;
        color:var(--dsw-alias-fg-secondary,#a9b0bd);background:transparent;
        border:1px solid transparent;text-decoration:none;transition:background .12s ease,color .12s ease}
      .x1o-dash-link:hover,.x1o-dash-link:focus-visible{background:var(--dsw-alias-bg-secondary,rgba(255,255,255,.08));
        color:var(--dsw-alias-fg-primary,#e7e9ee);outline:none}
      .x1o-dash-link:active{transform:translateY(1px)}
      .x1o-dash-link svg{display:block}
      :root{--x1o-pi-brand:#008C82}
      body[data-ds-dark-theme]{--x1o-pi-brand:#00F0D8}
      .x1o-pi-link{display:inline-flex;align-items:center;justify-content:center;flex:0 0 auto;
        box-sizing:border-box;min-width:26px;height:28px;padding:0 4px;border-radius:8px;cursor:pointer;
        color:var(--x1o-pi-brand)!important;background:transparent;
        border:1px solid transparent;text-decoration:none;
        font-family:inherit;font-size:12px;font-weight:600;line-height:1;letter-spacing:.2px;
        transition:background .12s ease,color .12s ease}
      .x1o-pi-link:hover,.x1o-pi-link:focus-visible{background:var(--dsw-alias-bg-secondary,rgba(255,255,255,.08));
        outline:none}
      .x1o-pi-link:active{transform:translateY(1px)}
      [data-collapsed="true"] .x1o-dash-link{width:36px;height:36px}
      .x1o-balance-chip{display:inline-flex;align-items:center;flex:0 0 auto;
        height:26px;padding:0 2px;margin-right:0;border-radius:8px;cursor:pointer;
        font-family:inherit;font-size:12px;font-weight:400;line-height:1;letter-spacing:normal;
        color:var(--dsw-alias-fg-primary,#f9fafb);background:transparent;border:0;
        text-decoration:none;white-space:nowrap;transition:opacity .12s ease}
      .x1o-balance-chip:hover,.x1o-balance-chip:focus-visible{filter:brightness(1.15);background:transparent;outline:none}
      .x1o-balance-chip:active{transform:translateY(1px)}
      .x1o-balance-chip[data-state="ok"]{color:var(--dsw-alias-state-success-primary,#22c55e)}
      .x1o-balance-chip[data-state="warn"]{color:var(--dsw-alias-state-warn-primary,#f59e0b)}
      .x1o-balance-chip[data-state="crit"]{color:var(--dsw-alias-state-error-primary,#f25a5a)}
      .x1o-balance-chip[data-state="err"]{color:var(--dsw-alias-fg-secondary,#a9b0bd);opacity:.55}
      /* 22.12.2026: Polza-баланс в строке настроек, между DeepSeek и Pi; свой чип вместо
         чипа плагина Polza (его вывод в sidebar.footer.action скрыт, меню открывается кликом
         по скрытой штатной кнопке — оно живёт в React-портале плагина). */
      [data-slot="sidebar.footer.action"] [data-plugin="@polza-ai/dsh-plugin-polza"]{display:none!important}
      /* 24.12.2026: информер Polza «≈ N ₽» в строке под полем ввода (между кэшем и контекстом). */
      [data-slot="conversation.composer.dock"] [data-plugin="@polza-ai/dsh-plugin-polza"]{display:none!important}
      .x1o-polza-chip{display:inline-flex;align-items:center;gap:4px;flex:0 0 auto;height:26px;
        padding:0 2px;border:0;border-radius:8px;background:transparent;cursor:pointer;
        font-family:inherit;font-size:12px;font-weight:400;line-height:1;letter-spacing:normal;
        color:var(--dsw-alias-fg-primary,#f9fafb);white-space:nowrap;
        transition:filter .12s ease,background .12s ease}
      .x1o-polza-chip:hover,.x1o-polza-chip:focus,.x1o-polza-chip:focus-visible,.x1o-polza-chip:active{filter:none;background:transparent!important;outline:none;box-shadow:none}
      .x1o-polza-chip:active{transform:translateY(1px)}
      .x1o-polza-chip .x1o-polza-val{display:inline-flex;align-items:center;height:26px;line-height:1;
        transform:translateY(1px);font-variant-numeric:tabular-nums;white-space:nowrap}
      .x1o-polza-chip .x1o-polza-mark{display:block;width:16px;height:16px;flex:0 0 auto;
        color:var(--dsw-alias-fg-secondary,#a9b0bd)}
      .x1o-polza-chip:hover .x1o-polza-mark,.x1o-polza-chip:focus-visible .x1o-polza-mark{color:var(--dsw-alias-fg-primary,#f9fafb)}
      .x1o-polza-chip[data-state="warn"] .x1o-polza-val{color:var(--dsw-alias-state-warn-primary,#f59e0b)}
      .x1o-polza-chip[data-state="crit"] .x1o-polza-val{color:var(--dsw-alias-state-error-primary,#f25a5a)}
      .x1o-polza-chip[data-state="err"]{opacity:.6}
            .x1o-desktop-btn{-webkit-app-region:no-drag;app-region:no-drag;display:inline-flex;align-items:center;justify-content:center;flex:0 0 auto;text-decoration:none;
        width:28px;height:28px;padding:0;border-radius:7px;cursor:pointer;border:0;background:transparent;
        color:var(--dsw-alias-fg-secondary,#a9b0bd)}
      .x1o-desktop-btn:hover,.x1o-desktop-btn:focus-visible{background:var(--dsw-alias-bg-secondary,rgba(255,255,255,.08));
        color:var(--dsw-alias-fg-primary,#f9fafb);outline:none}
      .x1o-desktop-btn svg{display:block}
      .x1o-load-chip{display:inline-flex;align-items:center;gap:3px;flex:0 0 auto;
        margin-left:0;margin-right:0;height:26px;padding:0 2px;border-radius:8px;cursor:pointer;font-family:inherit;
        font-size:12px;font-weight:400;line-height:1;letter-spacing:normal;
        color:var(--dsw-alias-fg-primary,#f9fafb);background:transparent;border:0;
        text-decoration:none;white-space:nowrap;font-variant-numeric:tabular-nums;
        transition:color .12s ease,opacity .12s ease}
      .x1o-load-chip svg{display:block;overflow:visible}
      .x1o-load-chip .x1o-ld-needle{transform-origin:8px 9px;transition:transform .45s ease-out}
      [data-x1o-gear]{flex:0 0 auto}
      [data-x1o-gear] svg{flex:0 0 auto}
      .x1o-load-chip[data-level="ok"]{color:#58d68d}
      .x1o-load-chip[data-level="warn"]{color:#f0b429}
      .x1o-load-chip[data-level="crit"]{color:#ff6b6b}
      .x1o-load-chip[data-level="err"]{color:#8b949e;opacity:.55}
      .x1o-load-chip:hover,.x1o-load-chip:focus-visible{filter:brightness(1.25);outline:none}
      /* 16.12.2026: цветовая подсветка строк сессий в сайдбаре (только палитра DSH).
         Красим ТОЛЬКО текст заголовка (без фона/полос/обводки — чтобы строка не выглядела кнопкой):
         run — выполняется сейчас (business/blue); wait — ждёт ответа (warn/amber);
         done — выполнила действие и не открыта с тех пор (success/green; ядро снимает при открытии). */
      [data-row-key^="session:"][data-x1o-state] > span:nth-child(2){font-weight:600;
        color:color-mix(in srgb,var(--x1o-hl) 72%,var(--dsw-alias-fg-primary,#f9fafb))!important}
      [data-row-key^="session:"][data-x1o-state="run"]{--x1o-hl:var(--dsw-alias-state-business-primary,#4d93f8)}
      [data-row-key^="session:"][data-x1o-state="wait"]{--x1o-hl:var(--dsw-alias-state-warn-primary,#f59e0b)}
      [data-row-key^="session:"][data-x1o-state="done"]{--x1o-hl:var(--dsw-alias-state-success-primary,#22c55e)}
      /* 22.12.2026: сворачиваемая группа «Архив» внизу списка рабочих пространств (по умолчанию свёрнута). */
      .x1o-archive-group{margin:0 8px 6px;padding-top:6px;border-top:1px solid var(--dsw-alias-border-l2,#ffffff1f);font-family:inherit;color:var(--dsw-alias-fg-secondary,#a9b0bd);flex:0 0 auto}
      .x1o-archive-head{display:flex;align-items:center;gap:6px;width:100%;height:30px;padding:0 6px;border:0;border-radius:8px;background:transparent;color:inherit;font:inherit;font-size:12.5px;font-weight:500;cursor:pointer;text-align:left;outline:none}
      .x1o-archive-head:hover,.x1o-archive-head:focus-visible{background:var(--dsw-alias-interactive-bg-hover,#ffffff14);color:var(--dsw-alias-fg-primary,#f9fafb)}
      .x1o-archive-chev{display:inline-flex;align-items:center;justify-content:center;width:14px;height:14px;flex:0 0 auto;transition:transform .12s ease;color:var(--dsw-alias-fg-secondary,#a9b0bd)}
      .x1o-archive-group[data-open="true"] .x1o-archive-chev{transform:rotate(90deg)}
      .x1o-archive-ico{display:inline-flex;align-items:center;justify-content:center;flex:0 0 auto;opacity:.85}
      .x1o-archive-label{flex:1 1 auto;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
      .x1o-archive-count{flex:0 0 auto;min-width:18px;padding:1px 6px;border-radius:999px;background:var(--dsw-alias-bg-secondary,#ffffff12);font-size:10.5px;font-weight:500;line-height:1.35;text-align:center;color:var(--dsw-alias-fg-secondary,#a9b0bd)}
      .x1o-archive-list{display:flex;flex-direction:column;gap:1px;margin:2px 0 0;padding:0;max-height:min(260px,38vh);overflow-y:auto;overscroll-behavior:contain}
      .x1o-archive-list[hidden]{display:none}
      .x1o-archive-row{display:flex;align-items:center;gap:7px;width:100%;min-height:30px;padding:4px 8px 4px 26px;border:0;border-radius:8px;background:transparent;color:var(--dsw-alias-fg-secondary,#aeb5bf);font:inherit;font-size:12.5px;line-height:1.25;cursor:pointer;text-align:left;outline:none}
      .x1o-archive-row:hover,.x1o-archive-row:focus-visible{background:var(--dsw-alias-interactive-bg-hover,#ffffff14);color:var(--dsw-alias-fg-primary,#f9fafb)}
      .x1o-archive-row .x1o-archive-title{flex:1 1 auto;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
      .x1o-archive-row .x1o-archive-meta{flex:0 0 auto;max-width:46%;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-size:10.5px;opacity:.72}
      .x1o-archive-empty{padding:5px 8px 5px 26px;font-size:11.5px;color:var(--dsw-alias-fg-secondary,#a9b0bd);opacity:.75}
      .x1o-archive-hint{padding:3px 8px 4px 26px;font-size:10.5px;line-height:1.35;color:var(--dsw-alias-fg-secondary,#a9b0bd);opacity:.68}
    `;

    function ensureStyle() {
      // 22.12.2026: при горячей подмене client.js старый <style> остаётся — обновляем его,
      // иначе новые классы (например, .x1o-polza-chip) остаются без CSS (кнопка с фоном).
      const old = document.getElementById('x1o-dash-link-style');
      if (old && old.textContent === style) return;
      const st = old || document.createElement('style');
      st.id = 'x1o-dash-link-style';
      st.textContent = style;
      if (!old) document.head.appendChild(st);
    }

    function makeLink() {
      const a = document.createElement('a');
      a.className = 'x1o-dash-link';
      a.href = '/ai/';
      a.title = 'Дашборд x1o.ru — приборная панель сервера';
      a.setAttribute('aria-label', 'Дашборд x1o.ru');
      a.setAttribute('data-x1o-dashboard-link', '1');
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      const svgNS = 'http://www.w3.org/2000/svg';
      const svg = document.createElementNS(svgNS, 'svg');
      svg.setAttribute('width', '16');
      svg.setAttribute('height', '16');
      svg.setAttribute('viewBox', '0 0 16 16');
      svg.setAttribute('fill', 'none');
      svg.setAttribute('aria-hidden', 'true');
      svg.setAttribute('focusable', 'false');
      ICON_PATH.forEach((d) => {
        const p = document.createElementNS(svgNS, 'path');
        p.setAttribute('d', d);
        p.setAttribute('stroke', 'currentColor');
        p.setAttribute('stroke-width', '1.3');
        p.setAttribute('stroke-linejoin', 'round');
        svg.appendChild(p);
      });
      a.appendChild(svg);
      return a;
    }

    function makePiLink() {
      const a = document.createElement('a');
      a.className = 'x1o-pi-link';
      a.href = '/pi/';
      a.title = 'Pi-agent — открыть x1o.ru/pi/ (запустить, если остановлен)';
      a.setAttribute('aria-label', 'Pi-agent');
      a.setAttribute('data-x1o-pi-link', '1');
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      a.textContent = 'Pi';
      a.addEventListener('click', () => {
        // Тот же запуск, что у кнопки «Pi-agent» на /ai/: systemctl start + health.
        // target=_blank сразу открывает /pi/ в новой вкладке, а POST остаётся
        // в текущей странице; keepalive — чтобы запрос не потерялся при переходе.
        fetch('/ai/api/fix', {
          method: 'POST',
          credentials: 'same-origin',
          cache: 'no-store',
          keepalive: true,
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ id: 'launch_pi' }),
        }).catch(() => {});
      });
      return a;
    }

    /** Pi-ярлык в широкой строке — строго между балансом и кнопкой «Дашборд». */
    function ensurePiLink(target, link, wide) {
      if (!wide || !target || !link) return;
      let pi = target.querySelector('[data-x1o-pi-link]');
      if (!pi) pi = makePiLink();
      if (pi.nextElementSibling !== link) target.insertBefore(pi, link);
    }

    // ===== 22.12.2026: чип баланса Polza.ai в строке настроек (между DeepSeek и Pi) =====
    // Штатный вывод плагина Polza (sidebar.footer.action) скрыт CSS; меню баланса открывает
    // его же React-компонент по программному клику на скрытую кнопку .pz-chip.
    const POLZA_MARK_PATHS = [
      'M14.4659 0C13.629 0 12.9506 0.678407 12.9506 1.51526V5.81199C12.9506 6.22638 13.1203 6.62269 13.4202 6.90865L16.9545 10.2784C17.5398 10.8365 18.4601 10.8366 19.0455 10.2786L22.5813 6.90868C22.589 6.90137 22.5966 6.89398 22.6041 6.88652C22.8899 6.60242 23.0512 6.21571 23.0512 5.81181V5.80639V1.51526C23.0512 0.678406 22.3728 0 21.5359 0H14.4659Z',
      'M2.77355 7.77176C2.18189 8.36342 2.18179 9.32265 2.77333 9.91444L5.80944 12.9518C6.10244 13.245 6.50273 13.4053 6.91707 13.3955L11.8006 13.2795C12.6093 13.2603 13.2603 12.6093 13.2795 11.8007L13.3954 6.91709C13.4053 6.50274 13.245 6.10245 12.9518 5.80944L9.91444 2.77333C9.32266 2.18179 8.36343 2.1819 7.77177 2.77355L2.77355 7.77176Z',
      'M0 21.5359C0 22.3728 0.678406 23.0512 1.51526 23.0512H5.81182C6.22631 23.0512 6.62271 22.8814 6.90868 22.5813L10.2786 19.0456C10.8366 18.4602 10.8365 17.5398 10.2784 16.9545L6.90865 13.4203C6.62269 13.1203 6.22638 12.9506 5.81199 12.9506H1.51526C0.678405 12.9506 0 13.629 0 14.4659V21.5359Z',
      'M7.77154 33.2279C8.36327 33.8197 9.32279 33.8198 9.91459 33.228L12.9521 30.1905C13.2451 29.8975 13.4053 29.4973 13.3954 29.0831L13.2795 24.1993C13.2603 23.3907 12.6093 22.7397 11.8006 22.7205L6.91708 22.6045C6.50273 22.5947 6.10244 22.755 5.80944 23.0482L2.77318 26.0857C2.1817 26.6774 2.18174 27.6366 2.77327 28.2282L7.77154 33.2279Z',
      'M21.5359 36C22.3728 36 23.0512 35.3216 23.0512 34.4847V30.1882C23.0512 29.7737 22.8814 29.3773 22.5813 29.0913L19.0455 25.7213C18.4601 25.1634 17.5398 25.1635 16.9545 25.7215L13.4202 29.0914C13.1203 29.3773 12.9506 29.7736 12.9506 30.188V34.4847C12.9506 35.3216 13.629 36 14.4659 36H21.5359Z',
      'M33.2281 28.2285C33.8199 27.6367 33.8199 26.6773 33.2281 26.0856L30.1905 23.0479C29.8975 22.7549 29.4973 22.5947 29.0831 22.6045L24.1993 22.7205C23.3906 22.7397 22.7396 23.3907 22.7204 24.1993L22.6045 29.0831C22.5947 29.4973 22.7549 29.8975 23.0479 30.1905L26.0855 33.2281C26.6773 33.8199 27.6367 33.8199 28.2284 33.2281L33.2281 28.2285Z',
      'M36 14.4659C36 13.629 35.3216 12.9506 34.4847 12.9506H30.1919H30.188C29.7849 12.9506 29.399 13.1112 29.1151 13.3959C29.1071 13.4039 29.0991 13.412 29.0913 13.4203L25.7215 16.9545C25.1635 17.5398 25.1634 18.4602 25.7213 19.0456L29.0913 22.5813C29.3773 22.8814 29.7736 23.0512 30.1881 23.0512H34.4847C35.3216 23.0512 36 22.3728 36 21.5359V14.4659Z',
      'M13.4354 18.0064C13.4354 15.4819 15.4819 13.4354 18.0064 13.4354C20.5309 13.4354 22.5775 15.4819 22.5775 18.0064C22.5775 20.531 20.5309 22.5775 18.0064 22.5775C15.4819 22.5775 13.4354 20.531 13.4354 18.0064Z',
      'M23.0512 5.80639V5.81181C23.0512 6.21571 22.8899 6.60242 22.6041 6.88652C22.6041 6.8967 22.6043 6.90689 22.6045 6.91709L22.7204 11.8007C22.7396 12.6093 23.3906 13.2603 24.1993 13.2795L29.0831 13.3955C29.0938 13.3957 29.1044 13.3959 29.1151 13.3959C29.399 13.1112 29.7849 12.9506 30.188 12.9506H30.1919L33.228 9.91458C33.8198 9.32278 33.8197 8.36325 33.2278 7.77153L28.2282 2.77326C27.6365 2.18174 26.6774 2.18171 26.0857 2.77318L23.0512 5.80639Z',
    ];
    const X1O_POLZA_TIMEOUT = 5000;

    function makePolzaChip() {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'x1o-polza-chip';
      btn.setAttribute('data-x1o-polza-chip', '1');
      btn.setAttribute('aria-label', 'Баланс Polza.ai — открыть меню баланса');
      // Критичные стили инлайном: виджет остаётся без фона даже при устаревшем <style>.
      btn.style.cssText = 'display:inline-flex;align-items:center;gap:4px;flex:0 0 auto;height:26px;'
        + 'padding:0 2px;border:0;border-radius:8px;background:transparent;cursor:pointer;'
        + 'font-family:inherit;font-size:12px;font-weight:400;line-height:1;letter-spacing:normal;'
        + 'color:var(--dsw-alias-fg-primary,#f9fafb);white-space:nowrap';
      btn.title = 'Баланс Polza.ai';
      const NS = 'http://www.w3.org/2000/svg';
      const svg = document.createElementNS(NS, 'svg');
      svg.setAttribute('class', 'x1o-polza-mark');
      svg.setAttribute('viewBox', '0 0 36 36');
      svg.setAttribute('width', '16');
      svg.setAttribute('height', '16');
      svg.setAttribute('fill', 'currentColor');
      svg.setAttribute('aria-hidden', 'true');
      svg.setAttribute('focusable', 'false');
      POLZA_MARK_PATHS.forEach((d) => {
        const path = document.createElementNS(NS, 'path');
        path.setAttribute('d', d);
        svg.appendChild(path);
      });
      const val = document.createElement('span');
      val.className = 'x1o-polza-val';
      val.textContent = '…';
      val.style.cssText = 'display:inline-flex;align-items:center;height:26px;line-height:1;'
        + 'transform:translateY(1px);font-variant-numeric:tabular-nums;white-space:nowrap';
      btn.append(svg, val);
      btn.addEventListener('click', () => {
        // Меню баланса — React-модалка плагина Polza; открываем её штатным кликом.
        const native = document.querySelector('[data-slot="sidebar.footer.action"] [data-plugin="@polza-ai/dsh-plugin-polza"] button.pz-chip')
          || document.querySelector('button.pz-chip');
        if (native) native.click();
        else window.open('https://polza.ai/dashboard', '_blank', 'noopener,noreferrer');
        refreshPolzaChip(btn);
      });
      return btn;
    }

    function polzaRub(v) {
      const n = Number(v);
      if (!Number.isFinite(n)) return '—';
      const digits = Math.abs(n) >= 100 ? 0 : Math.abs(n) >= 1 ? 1 : 2;
      return n.toLocaleString('ru-RU', { minimumFractionDigits: digits, maximumFractionDigits: digits }) + '₽';
    }

    async function refreshPolzaChip(chip) {
      const val = chip.querySelector('.x1o-polza-val');
      if (!val) return;
      try {
        const url = new URL('api/polza/state', document.baseURI).toString();
        const r = await fetch(url, { credentials: 'same-origin', cache: 'no-store' });
        const j = await r.json();
        if (!j || typeof j !== 'object') throw new Error('нет ответа');
        if (!j.signedIn) {
          val.textContent = 'Войти';
          chip.dataset.state = 'err';
          chip.title = 'Polza.ai: войти в Пользу — открыть меню баланса';
          return;
        }
        const bal = j.account && j.account.balance ? (j.account.balance.available ?? j.account.balance.amount) : null;
        val.textContent = polzaRub(bal);
        const lowAt = j.prefs && Number.isFinite(j.prefs.lowBalanceRub) ? j.prefs.lowBalanceRub : 50;
        const low = !!j.alert || (bal !== null && bal < lowAt);
        chip.dataset.state = j.alert ? 'crit' : (low ? 'warn' : 'ok');
        const amount = j.account && j.account.balance ? polzaRub(j.account.balance.amount) : '—';
        chip.title = (low ? 'Polza.ai — мало средств\n' : 'Polza.ai — баланс\n')
          + 'Доступно: ' + polzaRub(bal) + '\nНа счёте: ' + amount + '\nКлюч: ' + (j.keyHint || '—');
        chip.setAttribute('aria-label', 'Баланс Polza.ai: ' + polzaRub(bal) + ' — открыть меню баланса');
      } catch (e) {
        val.textContent = '—';
        chip.dataset.state = 'err';
        chip.title = 'Баланс Polza.ai недоступен: ' + String(e && e.message || e).slice(0, 120);
      }
    }

    let polzaChipTimer = null;
    function ensurePolzaChip(target, link, wide) {
      const existing = target.querySelector('[data-x1o-polza-chip]');
      if (!wide) {
        if (existing) existing.remove();
        return;
      }
      let chip = existing;
      if (!chip) {
        chip = makePolzaChip();
        refreshPolzaChip(chip);
        if (!polzaChipTimer) polzaChipTimer = setInterval(() => {
          const c = document.querySelector('[data-x1o-polza-chip]');
          if (c) refreshPolzaChip(c);
        }, 60000);
      }
      // Строго между DeepSeek-балансом и Pi (или перед «Дашборд», если Pi ещё нет).
      const before = target.querySelector('[data-x1o-pi-link]') || link;
      if (chip.parentElement !== target || chip.nextElementSibling !== before) target.insertBefore(chip, before);
    }

    const SYMBOL = { USD: '$', CNY: '¥', EUR: '€' };
    let chipTimer = null;
    let retryTimer = null;
    let loadTimer = null;

    function fmt(v, cur) {
      const n = Number(v);
      if (!Number.isFinite(n)) return '—';
      const s2 = Math.abs(n) >= 100 ? n.toFixed(1) : n.toFixed(2);
      return (SYMBOL[cur] || '') + s2;
    }

    function makeChip() {
      const a = document.createElement('a');
      a.className = 'x1o-balance-chip';
      a.href = 'https://platform.deepseek.com/usage';
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      a.setAttribute('data-x1o-balance-chip', '1');
      a.dataset.state = 'loading';
      const label = document.createElement('span');
      label.className = 'val';
      label.textContent = '…';
      a.append(label);
      a.title = 'Баланс DeepSeek API (Topped-up balance) — открыть platform.deepseek.com/usage';
      return a;
    }

    async function refreshChip(chip) {
      try {
        const url = new URL('x1o-balance', location.href.endsWith('/') ? location.href : location.href + '/');
        const r = await fetch(url.toString(), { credentials: 'same-origin', cache: 'no-store' });
        const j = await r.json();
        const val = chip.querySelector('.val');
        if (!j || !j.ok) {
          chip.dataset.state = 'err';
          val.textContent = '—';
          chip.title = 'Баланс DeepSeek недоступен: ' + (j && j.error ? j.error : 'нет ответа');
          if (!retryTimer) retryTimer = setTimeout(() => { retryTimer = null; refreshChip(chip); }, 30000);
          return;
        }
        const top = Number(j.topped_up);
        let level = 'ok';
        if (Number.isFinite(top)) {
          if (top < 5) level = 'crit';
          else if (top <= 10) level = 'warn';
          else level = 'ok';
        } else level = 'err';
        chip.dataset.state = level;
        chip.dataset.level = level;
        val.textContent = fmt(j.topped_up, j.currency);
        chip.title = `Topped-up balance: ${j.topped_up} ${j.currency}\nВсего: ${j.total} ${j.currency} (granted ${j.granted})`;
      } catch (e) {
        chip.dataset.state = 'err';
        const val = chip.querySelector('.val');
        if (val) val.textContent = '—';
        chip.title = 'Баланс DeepSeek недоступен: ' + String(e && e.message || e).slice(0, 120);
        if (!retryTimer) retryTimer = setTimeout(() => { retryTimer = null; refreshChip(chip); }, 30000);
      }
    }


    const LOAD_START = 210, LOAD_SWEEP = 240;   // те же углы, что у приборов /ai/
    function makeLoadChip() {
      const a = document.createElement('a');
      a.className = 'x1o-load-chip';
      a.href = '/ai/';
      a.setAttribute('data-x1o-load-chip', '1');
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      a.dataset.level = 'err';
      a.setAttribute('aria-label', 'Load 1m — открыть дашборд /ai/');
      a.title = 'Load 1m — средняя нагрузка за минуту, % от 4 vCPU · открыть дашборд /ai/';
      const NS = 'http://www.w3.org/2000/svg';
      const svg = document.createElementNS(NS, 'svg');
      svg.setAttribute('width', '16'); svg.setAttribute('height', '16');
      svg.setAttribute('viewBox', '0 0 16 16'); svg.setAttribute('fill', 'none');
      svg.setAttribute('aria-hidden', 'true');
      // дуга шкалы 240° (как прибор на /ai/) + стрелка
      const arc = document.createElementNS(NS, 'path');
      arc.setAttribute('d', 'M2.9 11.9 A7 7 0 1 1 13.1 11.9');
      arc.setAttribute('stroke', 'currentColor'); arc.setAttribute('stroke-width', '1.4');
      arc.setAttribute('stroke-linecap', 'round'); arc.setAttribute('opacity', '.45');
      const needle = document.createElementNS(NS, 'g');
      needle.setAttribute('class', 'x1o-ld-needle');
      const nl = document.createElementNS(NS, 'line');
      nl.setAttribute('x1', '8'); nl.setAttribute('y1', '9');
      nl.setAttribute('x2', '12'); nl.setAttribute('y2', '9');
      nl.setAttribute('stroke', 'currentColor'); nl.setAttribute('stroke-width', '1.5');
      nl.setAttribute('stroke-linecap', 'round');
      const hub = document.createElementNS(NS, 'circle');
      hub.setAttribute('cx', '8'); hub.setAttribute('cy', '9'); hub.setAttribute('r', '1.3');
      hub.setAttribute('fill', 'currentColor');
      needle.append(nl, hub);
      svg.append(arc, needle);
      const val = document.createElement('span');
      val.className = 'val'; val.textContent = '…';
      a.append(svg, val);   // интерактивный индикатор + процент, без слова Load
      return a;
    }

    async function refreshLoad(chip) {
      if (document.visibilityState !== 'visible') return;   // как приборы на /ai/: в фоне не опрашиваем
      try {
        const url = new URL('x1o-load', location.href.endsWith('/') ? location.href : location.href + '/');
        const r = await fetch(url.toString(), { credentials: 'same-origin', cache: 'no-store' });
        const j = await r.json();
        const val = chip.querySelector('.val');
        if (!j || !j.ok) { chip.dataset.level = 'err'; if (val) val.textContent = '—%'; return; }
        const pct = Math.max(0, Math.min(999, Number(j.pct) || 0));
        chip.dataset.level = j.level || 'ok';
        if (val) val.textContent = Math.round(pct) + '%';
        const ang = LOAD_START - LOAD_SWEEP * Math.min(100, pct) / 100;
        const nd = chip.querySelector('.x1o-ld-needle');
        if (nd) nd.style.transform = 'rotate(' + (-ang).toFixed(1) + 'deg)';
        chip.title = 'Load 1m: ' + Number(j.load1).toFixed(2) + ' на ' + j.cores + ' vCPU = ' + pct + '%'
          + ' (порог: 80% жёлтый, 100% красный) · открыть дашборд /ai/';
      } catch (e) {
        chip.dataset.level = 'err';
        const val = chip.querySelector('.val');
        if (val) val.textContent = '—%';
        chip.title = 'Load недоступен: ' + String(e && e.message || e).slice(0, 120);
      }
    }

    function makeDesktopBtn() {
      // «Рабочий стол» без VNC: JPEG-поток /ai/desk — работает и в WebView приложения
      const a = document.createElement('a');
      a.className = 'x1o-desktop-btn';
      // Запасная ссылка (если JS-хук панели ещё не поднялся / открыли в новой вкладке):
      // именно экран «Рабочего стола» (:97, /desk/), а не отдельный браузер :98 (/browser/).
      a.href = '/desk/desk-viewer.html?v=3';
      a.setAttribute('data-x1o-desktop-btn', '1');
      a.title = 'Рабочий стол — экран VPS (открывается в панели DSH)';
      a.setAttribute('aria-label', 'Рабочий стол');
      const NS = 'http://www.w3.org/2000/svg';
      const svg = document.createElementNS(NS, 'svg');
      svg.setAttribute('width', '16'); svg.setAttribute('height', '16');
      svg.setAttribute('viewBox', '0 0 16 16'); svg.setAttribute('fill', 'none');
      const rect = document.createElementNS(NS, 'rect');
      rect.setAttribute('x', '1.5'); rect.setAttribute('y', '2.5');
      rect.setAttribute('width', '13'); rect.setAttribute('height', '9'); rect.setAttribute('rx', '1.5');
      rect.setAttribute('stroke', 'currentColor'); rect.setAttribute('stroke-width', '1.3');
      const stand = document.createElementNS(NS, 'path');
      stand.setAttribute('d', 'M5.5 14h5M8 11.5V14');
      stand.setAttribute('stroke', 'currentColor'); stand.setAttribute('stroke-width', '1.3');
      stand.setAttribute('stroke-linecap', 'round');
      svg.append(rect, stand);
      a.appendChild(svg);
      return a;
    }


    // «Ещё» внизу панели → иконка шестерёнки DSH (кнопка меню аккаунта остаётся рабочей)
    function mountAccountGear() {
      const btn = document.querySelector('button[aria-label="Меню аккаунта"]');
      if (!btn) return false;
      const use = btn.querySelector('svg use');
      if (use && use.getAttribute('href') !== '#dsw-icon-settings-outline-medium') {
        use.setAttribute('href', '#dsw-icon-settings-outline-medium');
        use.setAttributeNS('http://www.w3.org/1999/xlink', 'xlink:href', '#dsw-icon-settings-outline-medium');
      }
      // В узкой панели (264 px) ряд из 5 элементов: кнопку и иконку нельзя сжимать до нуля,
      // иначе шестерёнка исчезает (svg width=0) — держим 28 px и оставляем место чипам.
      btn.style.flex = '0 0 auto';
      btn.style.minWidth = '28px';
      btn.style.width = '28px';
      btn.style.padding = '6px';
      const svg = btn.querySelector('svg');
      if (svg) {
        svg.setAttribute('width', '16'); svg.setAttribute('height', '16');
        svg.style.flex = '0 0 auto';
      }
      const label = btn.querySelector('span');
      if (label) label.style.display = 'none';
      btn.setAttribute('data-x1o-gear', '1');
      btn.title = 'Настройки и меню аккаунта';
      return true;
    }

    function mountDesktopBtn() {
      if (!window.x1oDesktopCapture) {
        window.x1oDesktopCapture = true;
        window.addEventListener('click', (ev) => {
          const t = ev.target;
          const a = t && t.closest ? t.closest('[data-x1o-desktop-btn]') : null;
          if (!a) return;
          ev.preventDefault();
          ev.stopPropagation();
          if (ev.stopImmediatePropagation) ev.stopImmediatePropagation();
          // Сначала пробуем встроенный «Рабочий стол» (плагин @local/dsh-desk),
          // страница /desk/ — только запасной вариант. Если клиент панели ещё не
          // успел зарегистрировать __dshDeskOpen (первая секунда после загрузки),
          // даём ему 350 мс и только потом уходим на /desk/.
          const href = a.getAttribute('href') || '/desk/desk-viewer.html?v=3';
          if (typeof window.__dshDeskOpen === 'function') {
            try { window.__dshDeskOpen(); return; } catch { /* fallback ниже */ }
          }
          setTimeout(() => {
            if (typeof window.__dshDeskOpen === 'function') {
              try { window.__dshDeskOpen(); return; } catch { /* fallback ниже */ }
            }
            window.location.assign(href);
          }, 350);
        }, true);
      }
      if (document.querySelector('[data-x1o-desktop-btn]')) return true;
      const anchorBtn = document.querySelector('[aria-label="Другие действия"]')
        || document.querySelector('[aria-label="Открыть правую боковую панель"]');
      if (!anchorBtn || !anchorBtn.parentElement) return false;
      anchorBtn.parentElement.insertBefore(makeDesktopBtn(), anchorBtn);
      return true;
    }

    /** Куда вставлять: в широкой панели — справа от настроек, в рейле (56 px) — над ними. */
    function mount() {
      const trigger = document.querySelector('[aria-label="Меню аккаунта"]');
      if (!trigger) return false;
      const row = trigger.closest('[class*="triggerRow"]') || trigger.parentElement;
      if (!row) return false;
      ensureStyle();
      const existing = document.querySelector('[data-x1o-dashboard-link]');
      const wide = row.getBoundingClientRect().width > 100;
      const actions = (() => {
        const seat = document.querySelector('[data-slot="sidebar.footer.action"]');
        return seat && seat.parentElement;
      })();
      const target = wide ? row : (actions || row.parentElement);
      // 0.5.22: Load / баланс / Pi распределяются равномерно между настройками и дашбордом:
      // DSH-овский gap 8 px убираем, свободное место делим через space-between.
      if (wide) {
        row.style.justifyContent = 'space-between';
        row.style.gap = '0px';
      } else {
        row.style.justifyContent = '';
        row.style.gap = '';
      }
      if (existing && existing.parentElement === target) {
        ensurePiLink(target, existing, wide);
        ensurePolzaChip(target, existing, wide);
        return true;
      }
      const link = existing || makeLink();
      if (wide) {
        // настройки занимают всю строку — разрешаем им сжаться, чтобы кнопка встала справа
        const seat = row.querySelector('[data-slot="settings.launcher"]');
        const settingsItem = seat ? seat.firstElementChild : null;
        [seat, settingsItem, row.firstElementChild].forEach((el) => {
          if (!el || !el.style) return;
          el.style.minWidth = '';
        });
        if (seat && seat.style) seat.style.flex = '1 1 auto';
        if (settingsItem && settingsItem.style) {
          settingsItem.style.flex = '0 0 auto';
          settingsItem.style.minWidth = '28px';
        }
      }
      target.appendChild(link);
      if (wide) {
        let chip = target.querySelector('[data-x1o-balance-chip]');
        if (!chip) {
          chip = makeChip();
          target.insertBefore(chip, link);
          refreshChip(chip);
          if (!chipTimer) chipTimer = setInterval(() => {
            const c = document.querySelector('[data-x1o-balance-chip]');
            if (c) refreshChip(c);
          }, 60000);
        }
        let loadChip = target.querySelector('[data-x1o-load-chip]');
        if (!loadChip) {
          loadChip = makeLoadChip();
          target.insertBefore(loadChip, chip);
          refreshLoad(loadChip);
          if (!loadTimer) loadTimer = setInterval(() => {
            const c = document.querySelector('[data-x1o-load-chip]');
            if (c) refreshLoad(c);
          }, 2000);
          document.addEventListener('visibilitychange', () => {
            if (document.visibilityState === 'visible') {
              const c = document.querySelector('[data-x1o-load-chip]');
              if (c) refreshLoad(c);
            }
          });
        }
      }
      ensurePiLink(target, link, wide);
      ensurePolzaChip(target, link, wide);
      return true;
    }

    // ===== 16.12.2026: состояние сессий для подсветки; «прочитано» хранится на сервере =====
    // GET  /x1o-session-states      → {sessions:[{id,updatedAt,running,blank}], seen:{id:updatedAt}|null}
    // POST /x1o-session-states/seen → отметить сессию открытой/прочитанной ({id, updatedAt})
    // Сессия с updatedAt > seen и не running = «выполнила действие, а вы её не открывали» (зелёный);
    // это переживает перезагрузку страницы/приложения, т.к. seen лежит на сервере, а updatedAt —
    // durable-время последнего сообщения сессии (то же, что сортирует список).
    const SESSION_STATE_API = 'x1o-session-states';
    const sessionState = {
      loaded: false, needInit: false, fetching: false, at: 0, lastError: '',
      sessions: new Map(), seen: {}, wait: {}, lastSelected: '', lastMarked: new Map(),
    };

    function apiUrl(name) {
      const base = location.href.endsWith('/') ? location.href : location.href + '/';
      return new URL(name, base).toString();
    }
    function seenOf(id) {
      const v = sessionState.seen[id];
      return typeof v === 'number' && isFinite(v) ? v : 0;
    }
    // activityAt — время последней активности сессии (mtime транскрипта; сервер считает),
    // а не lastPromptAt: агент мог доработать и завершить ход позже последнего сообщения.
    function actOf(s) {
      if (!s) return 0;
      if (Number.isFinite(s.activityAt)) return s.activityAt;
      return Number.isFinite(s.updatedAt) ? s.updatedAt : 0;
    }
    function domDoneIds() {
      const done = new Set();
      document.querySelectorAll('[data-row-key^="session:"]').forEach((row) => {
        const id = (row.getAttribute('data-row-key') || '').slice('session:'.length);
        const slot = row.firstElementChild;
        const dot = slot && slot.querySelector ? slot.querySelector('[data-state]') : null;
        if (dot && dot.getAttribute('data-state') === 'done') done.add(id);
      });
      return done;
    }
    function markSeen(id, updatedAt) {
      if (!id || !isFinite(updatedAt)) return;
      if (updatedAt <= seenOf(id)) return;
      sessionState.seen[id] = updatedAt; // оптимистично: зелёный снимается сразу
      if (sessionState.lastMarked.get(id) === updatedAt) return;
      sessionState.lastMarked.set(id, updatedAt);
      try {
        fetch(apiUrl(SESSION_STATE_API + '/seen'), {
          method: 'POST', credentials: 'same-origin', cache: 'no-store',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ id, updatedAt }),
        }).then((r) => r.json()).then((j) => {
          if (j && j.ok && j.seen && typeof j.seen === 'object') sessionState.seen = j.seen;
        }).catch(() => { /* повторим при следующем тике, если что */ });
      } catch (e) { /* ignore */ }
    }
    // Янтарный «ждёт вашего действия» тоже переживает перезагрузку: когда видим warning ядра,
    // запоминаем id на сервере; снимаем при открытии сессии или когда она продолжила работу
    // (updatedAt стал больше отметки ожидания).
    function markWaiting(id, waiting) {
      if (!id) return;
      const cur = sessionState.wait[id] || 0;
      if (waiting) {
        if (cur) return;
        sessionState.wait[id] = Date.now();
      } else {
        if (!cur) return;
        delete sessionState.wait[id];
      }
      try {
        fetch(apiUrl(SESSION_STATE_API + '/wait'), {
          method: 'POST', credentials: 'same-origin', cache: 'no-store',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ id, waiting: !!waiting }),
        }).then((r) => r.json()).then((j) => {
          if (j && j.ok && j.wait && typeof j.wait === 'object') sessionState.wait = j.wait;
        }).catch(() => { /* ignore */ });
      } catch (e) { /* ignore */ }
    }
    function buildInitSeen(sessions) {
      const init = {};
      const domDone = domDoneIds();
      for (const s of sessions) {
        if (domDone.has(s.id)) continue; // текущие зелёные (done) остаются непрочитанными
        init[s.id] = actOf(s);
      }
      return init;
    }
    async function postSeenBulk(init, migrate) {
      const pr = await fetch(apiUrl(SESSION_STATE_API + '/seen'), {
        method: 'POST', credentials: 'same-origin', cache: 'no-store',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ seen: init, migrate: !!migrate }),
      });
      const pj = await pr.json();
      if (pj && pj.ok && pj.seen && typeof pj.seen === 'object') sessionState.seen = pj.seen;
      if (pj && pj.ok && pj.wait && typeof pj.wait === 'object') sessionState.wait = { ...pj.wait };
      return pj;
    }
    async function fetchSessionStates() {
      if (sessionState.fetching) return;
      sessionState.fetching = true;
      try {
        const r = await fetch(apiUrl(SESSION_STATE_API), { credentials: 'same-origin', cache: 'no-store' });
        if (!r.ok) throw new Error('HTTP ' + r.status);
        const j = await r.json();
        if (!j || !j.ok) throw new Error((j && j.error) || 'bad response');
        const sessions = Array.isArray(j.sessions) ? j.sessions.filter((s) => s && s.id) : [];
        sessionState.sessions = new Map(sessions.map((s) => [s.id, s]));
        if (j.wait && typeof j.wait === 'object') sessionState.wait = { ...j.wait };
        if (j.seen && typeof j.seen === 'object') {
          sessionState.seen = { ...j.seen };
          sessionState.loaded = true;
          sessionState.needInit = false;
          if (j.migrate) {
            // миграция v1→v2: старый seen = lastPromptAt; поднимаем до activityAt для всех,
            // КРОМЕ строк, которые сейчас done (их зелёный сохраняем).
            const bump = {};
            const done = domDoneIds();
            for (const s of sessions) {
              if (done.has(s.id)) continue;
              const a = actOf(s);
              if (a > seenOf(s.id)) bump[s.id] = a;
            }
            try { await postSeenBulk(bump, true); } catch (e) { /* повторим на следующем тике */ }
          }
        } else if (document.querySelectorAll('[data-row-key^="session:"]').length === 0) {
          // первый запуск, строки ещё не отрисованы — инициализируем чуть позже, чтобы не
          // потерять текущие зелёные (done) строки
          sessionState.needInit = true;
          sessionState.loaded = false;
          return;
        } else {
          // первый запуск: всё, что уже видели (кроме текущих done), считаем прочитанным
          const init = buildInitSeen(sessions);
          try { await postSeenBulk(init, true); } catch (e) { sessionState.seen = init; }
          sessionState.loaded = true;
          sessionState.needInit = false;
        }
        sessionState.at = Date.now();
        sessionState.lastError = '';
      } catch (e) {
        sessionState.lastError = String((e && e.message) || e).slice(0, 120);
        // серверный маршрут недоступен — работаем по DOM-статусам ядра, как раньше
      } finally {
        sessionState.fetching = false;
        decorateSessionRows();
      }
    }
    function startSessionStateSync() {
      if (window.x1oSessionStateSync) return;
      window.x1oSessionStateSync = true;
      fetchSessionStates();
      setInterval(() => { if (document.visibilityState !== 'hidden') fetchSessionStates(); }, 4000);
      document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'visible') fetchSessionStates();
      });
    }

    // Подсветка строк сессий: run (синий) — выполняется сейчас; wait (янтарный) — ждёт ответа;
    // done (зелёный) — выполнила действие и не открыта с тех пор (переживает перезагрузку).
    // Источник: живой StateDot ядра (ongoing/warning/done) + серверные updatedAt vs seen.
    function decorateSessionRows() {
      try {
        const rows = [...document.querySelectorAll('[data-row-key^="session:"]')];
        let selectedId = '';
        for (const row of rows) {
          const key = row.getAttribute('data-row-key') || '';
          const id = key.slice('session:'.length);
          const selected = row.getAttribute('aria-selected') === 'true';
          if (selected) selectedId = id;
          const slot = row.firstElementChild;
          const dot = slot && slot.querySelector ? slot.querySelector('[data-state]') : null;
          const ds = dot ? dot.getAttribute('data-state') : '';
          const s = sessionState.sessions.get(id);
          const wts = sessionState.wait[id] || 0;
          const act = actOf(s);
          let state = '';
          if (ds === 'warning') state = 'wait';
          else if (ds === 'ongoing' || (s && s.running === true)) state = 'run';
          else if (selected) state = '';
          else if (wts && (!s || act <= wts)) state = 'wait';
          else if (ds === 'done' || (sessionState.loaded && s && act > seenOf(id))) state = 'done';
          if (state) {
            if (row.getAttribute('data-x1o-state') !== state) row.setAttribute('data-x1o-state', state);
          } else if (row.hasAttribute('data-x1o-state')) {
            row.removeAttribute('data-x1o-state');
          }
          if (selected) {
            // открытая (выбранная) сессия = прочитана: seen догоняет updatedAt, ожидание снимается
            if (sessionState.wait[id]) markWaiting(id, false);
            if (sessionState.loaded && s && act > 0) markSeen(id, act);
          } else if (ds === 'warning') {
            markWaiting(id, true); // живое ожидание ядра — запоминаем, чтобы пережило перезагрузку
          }
        }
        if (sessionState.needInit && rows.length > 0 && !sessionState.fetching) fetchSessionStates();
        if (selectedId !== sessionState.lastSelected) {
          sessionState.lastSelected = selectedId;
          if (selectedId) fetchSessionStates();
        }
      } catch (e) { /* ignore */ }
    }

    let mo = null;
    function watch() {
      if (mo) return;
      let timer = null;
      mo = new MutationObserver(() => {
        if (timer) return;
        timer = setTimeout(() => {
          timer = null;
          mount();
          decorateSessionRows();
          ensureArchiveGroup();
        }, 120);
      });
      mo.observe(document.documentElement, { childList: true, subtree: true });
      window.addEventListener('resize', () => setTimeout(mount, 150));
      setInterval(mount, 4000); // страховка: SPA-навигация без мутаций строки
      setInterval(mountDesktopBtn, 4000);
      setInterval(mountAccountGear, 4000);
      setInterval(decorateSessionRows, 1500); // страховка: смена статуса без замены узлов
    }

    // Убираем всплывающую подпись «Свернуть боковую панель» (tooltip при фокусе на кнопке):
    // остальные подсказки DSH не трогаем — фильтр только по этому тексту.
    function installTooltipFilter() {
      if (window.x1oTooltipFilter) return;
      window.x1oTooltipFilter = true;
      const isBad = (el) => {
        try {
          if (!el || el.getAttribute('role') !== 'tooltip') return false;
          const t = (el.textContent || '').trim().toLowerCase();
          return t === 'свернуть боковую панель' || t === 'collapse sidebar';
        } catch (e) { return false; }
      };
      const check = (node) => {
        try {
          const el = node && node.nodeType === 1 ? node : (node && node.parentElement);
          if (!el || !el.closest) return;
          const tip = el.closest('[role="tooltip"]');
          if (tip && isBad(tip)) tip.style.display = 'none';
        } catch (e) { /* ignore */ }
      };
      const mo = new MutationObserver((muts) => {
        for (const m of muts) {
          if (m.type === 'childList') {
            m.addedNodes && m.addedNodes.forEach(check);
          } else {
            check(m.target);
          }
        }
      });
      mo.observe(document.documentElement, {
        childList: true, subtree: true, characterData: true, attributes: true,
        attributeFilter: ['role', 'data-portal', 'style'],
      });
      try { document.querySelectorAll('[role="tooltip"]').forEach((n) => { if (isBad(n)) n.style.display = 'none'; }); } catch (e) { /* ignore */ }
    }

    // Свайп от левого края вправо открывает боковое меню DSH (как на телефоне)
    function installSidebarSwipe() {
      if (window.x1oSidebarSwipe) return;
      window.x1oSidebarSwipe = true;
      let sx = null, sy = null;
      const start = (e) => {
        const t = e.touches && e.touches[0];
        if (!t) return;
        sx = t.clientX <= 36 ? t.clientX : null;
        sy = t.clientY;
      };
      const end = (e) => {
        if (sx === null) return;
        const t = e.changedTouches && e.changedTouches[0];
        const dx = t ? t.clientX - sx : 0;
        const dy = t ? Math.abs(t.clientY - sy) : 999;
        sx = null;
        if (dx < 60 || dy > 80) return;
        const opener = document.querySelector('[data-sidebar-opener]');
        if (!opener) return;
        const label = (opener.getAttribute('aria-label') || '').toLowerCase();
        if (label && !label.includes('откр') && !label.includes('open')) return;
        opener.click();
      };
      document.addEventListener('touchstart', start, { passive: true });
      document.addEventListener('touchend', end, { passive: true });
    }

    // ===== 22.12.2026: группа «Архив» с архивными чатами =====
    // Внизу списка рабочих пространств; по умолчанию свёрнута; раскрывается по клику.
    // Данные — штатные клиентские сервисы sessions/workspaces, открытие — uiWorkspace.openSession.
    let pluginCtx = null;
    let archiveOpen = false;
    let archiveSubscribed = false;

    function archiveService(name) {
      try { return pluginCtx && typeof pluginCtx.get === 'function' ? pluginCtx.get(name) : null; } catch (e) { return null; }
    }
    function archiveSnapshot(service) {
      try { return service && service.list && typeof service.list.getSnapshot === 'function' ? service.list.getSnapshot() : null; } catch (e) { return null; }
    }
    function archiveDate(ts) {
      if (!ts) return '';
      try { return new Date(ts).toLocaleDateString('ru-RU', { day: '2-digit', month: '2-digit' }); } catch (e) { return ''; }
    }
    function archiveWorkspaceLabel(w, s) {
      if (w && w.title) return w.title;
      const p = (w && w.path) || (s && s.cwd) || '';
      if (!p) return 'Без рабочего пространства';
      const parts = String(p).replace(/\/+$/, '').split('/');
      return parts[parts.length - 1] || p;
    }
    function pluralChats(n) {
      const m = n % 10, h = n % 100;
      if (m === 1 && h !== 11) return 'чат';
      if (m >= 2 && m <= 4 && (h < 12 || h > 14)) return 'чата';
      return 'чатов';
    }
    function archiveData() {
      const sessions = archiveService('sessions');
      const workspaces = archiveService('workspaces');
      if (!sessions || !workspaces) return null;
      const ssnap = archiveSnapshot(sessions);
      const wsnap = archiveSnapshot(workspaces);
      if (!ssnap || !wsnap) return null;
      const byId = ssnap.byId || {};
      const wsBySession = new Map();
      for (const w of (wsnap.items || [])) {
        for (const sid of (w.sessionIds || [])) wsBySession.set(sid, w);
      }
      const rows = [];
      for (const sid of (wsnap.archivedSessionIds || [])) {
        const s = byId[sid];
        if (!s) continue;
        if (s.origin === 'subagent') continue;
        const title = s.blank ? 'Без названия' : (s.title || s.displayTitle || 'Без названия');
        rows.push({
          id: sid,
          title,
          workspace: archiveWorkspaceLabel(wsBySession.get(sid), s),
          updatedAt: Number(s.updatedAt) || 0,
        });
      }
      rows.sort((a, b) => b.updatedAt - a.updatedAt);
      return rows;
    }
    function refreshArchiveGroup() {
      const node = document.querySelector('[data-x1o-archive-group]');
      if (node) renderArchiveGroup(node);
      else ensureArchiveGroup();
    }
    function subscribeArchive() {
      if (archiveSubscribed) return;
      const sessions = archiveService('sessions');
      const workspaces = archiveService('workspaces');
      if (!sessions || !workspaces) return;
      try {
        if (sessions.list && typeof sessions.list.subscribe === 'function') sessions.list.subscribe(refreshArchiveGroup);
        if (workspaces.list && typeof workspaces.list.subscribe === 'function') workspaces.list.subscribe(refreshArchiveGroup);
        archiveSubscribed = true;
      } catch (e) { /* повторим на следующем тике */ }
    }
    function renderArchiveGroup(node) {
      const rows = archiveData();
      if (rows === null) return;
      const sig = JSON.stringify([archiveOpen, rows.map(r => [r.id, r.title, r.workspace, r.updatedAt])]);
      if (node.dataset.archiveSig === sig && node.parentElement) return;
      node.dataset.archiveSig = sig;
      node.dataset.open = archiveOpen ? 'true' : 'false';
      node.textContent = '';
      const head = document.createElement('button');
      head.type = 'button';
      head.className = 'x1o-archive-head';
      head.setAttribute('data-x1o-archive-toggle', '');
      head.setAttribute('aria-expanded', archiveOpen ? 'true' : 'false');
      head.setAttribute('aria-controls', 'x1o-archive-list');
      head.title = archiveOpen ? 'Свернуть архив' : 'Показать архивные чаты (клик по чату вернёт его из архива)';
      head.innerHTML = '<span class="x1o-archive-chev" aria-hidden="true"><svg width="12" height="12" viewBox="0 0 12 12"><path d="M3.6 2.2 7.8 6l-4.2 3.8z" fill="currentColor"/></svg></span>'
        + '<span class="x1o-archive-ico" aria-hidden="true"><svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.25" stroke-linecap="round" stroke-linejoin="round"><path d="M2 3.2h12v3H2z"/><path d="M3 6.2h10v7.3H3z"/><path d="M6 8.9h4"/></svg></span>'
        + '<span class="x1o-archive-label">Архив</span>'
        + '<span class="x1o-archive-count" data-x1o-archive-count></span>';
      const count = head.querySelector('[data-x1o-archive-count]');
      if (count) count.textContent = String(rows.length);
      head.setAttribute('aria-label', 'Архив, ' + rows.length + ' ' + pluralChats(rows.length));
      head.addEventListener('click', () => {
        archiveOpen = !archiveOpen;
        node.dataset.archiveSig = '';
        node.dataset.open = archiveOpen ? 'true' : 'false';
        renderArchiveGroup(node);
        const fresh = node.querySelector('[data-x1o-archive-toggle]');
        if (fresh && typeof fresh.focus === 'function') fresh.focus();
      });
      node.appendChild(head);
      const list = document.createElement('div');
      list.className = 'x1o-archive-list';
      list.id = 'x1o-archive-list';
      list.setAttribute('role', 'group');
      list.setAttribute('aria-label', 'Архивные чаты');
      list.hidden = !archiveOpen;
      if (!rows.length) {
        const empty = document.createElement('div');
        empty.className = 'x1o-archive-empty';
        empty.textContent = 'Архив пуст';
        list.appendChild(empty);
      } else {
        const hint = document.createElement('div');
        hint.className = 'x1o-archive-hint';
        hint.textContent = 'Клик по чату — вернуть из архива и открыть';
        list.appendChild(hint);
        for (const row of rows) {
          const b = document.createElement('button');
          b.type = 'button';
          b.className = 'x1o-archive-row';
          b.setAttribute('data-x1o-archive-session', row.id);
          b.title = row.title + ' — ' + row.workspace + ' · клик: вернуть из архива и открыть';
          const t = document.createElement('span');
          t.className = 'x1o-archive-title';
          t.textContent = row.title;
          const m = document.createElement('span');
          m.className = 'x1o-archive-meta';
          const dt = archiveDate(row.updatedAt);
          m.textContent = row.workspace + (dt ? ' · ' + dt : '');
          b.appendChild(t);
          b.appendChild(m);
          b.addEventListener('click', async () => {
            // Ядро DSH очищает выбранный архивный чат (clearArchivedCurrent), поэтому
            // сначала возвращаем из архива, затем открываем; группа сворачивается.
            const ui = archiveService('uiWorkspace');
            if (!ui) { console.warn('archive: uiWorkspace недоступен'); return; }
            try {
              if (typeof ui.unarchiveSession === 'function') await ui.unarchiveSession(row.id);
              archiveOpen = false;
              refreshArchiveGroup();
              if (typeof ui.openSession === 'function') ui.openSession(row.id);
            } catch (e) {
              console.warn('archive: restore/open failed', e);
            }
          });
          list.appendChild(b);
        }
      }
      node.appendChild(list);
    }
    function ensureArchiveGroup() {
      // Группа живёт НАД нижним футером сайдбара (всегда видна, не уезжает за пределы списка),
      // но только в широком режиме: в рейле (свёрнутый сайдбар) её нет.
      const area = document.querySelector('[data-sidebar-list-area]');
      const foot = document.querySelector('[class*="footArea"]');
      const host = area && foot ? foot.parentElement : null;
      const old = document.querySelector('[data-x1o-archive-group]');
      // В рейле (свёрнутый сайдбар) listArea остаётся в DOM шириной ~35px — группу там не показываем.
      const wide = !!(area && area.getBoundingClientRect().width >= 120);
      if (!wide || !host) {
        if (old) old.remove();
        return;
      }
      let node = old;
      if (node && node.parentElement !== host) { node.remove(); node = null; }
      if (!node) {
        node = document.createElement('section');
        node.className = 'x1o-archive-group';
        node.setAttribute('data-x1o-archive-group', '');
        node.setAttribute('aria-label', 'Архив');
      }
      if (node.nextElementSibling !== foot) host.insertBefore(node, foot);
      renderArchiveGroup(node);
    }
    function initArchiveGroup() {
      if (window.x1oArchiveGroupInit) return;
      window.x1oArchiveGroupInit = true;
      subscribeArchive();
      ensureArchiveGroup();
      setInterval(() => { subscribeArchive(); ensureArchiveGroup(); }, 2000);
    }

    function boot() {
      if (!document.body) {
        document.addEventListener('DOMContentLoaded', boot, { once: true });
        return;
      }
      mount();
      mountDesktopBtn();
      mountAccountGear();
      decorateSessionRows();
      startSessionStateSync();
      installSidebarSwipe();
      installTooltipFilter();
      initArchiveGroup();
      watch();
    }

    return {
      name: '@local/dsh-dashboard-link',
      apply(c) {
        pluginCtx = c || null;
        boot();
      },
    };
  },
});
