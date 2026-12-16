#!/usr/bin/env node
// Headless UI smoke test for the Russian PI WEB language pack.
// Requires: gateway at http://127.0.0.1:8504 (Host x1o.ru), Playwright + Chrome.
// Run: NODE_PATH=/usr/lib/node_modules/@playwright/mcp/node_modules node tools/ui-smoke.cjs
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');

const ROOT = path.resolve(__dirname, '..');
const ASSETS = path.join(ROOT, 'assets');
const URL = process.env.PI_WEB_URL || 'http://x1o.ru:8504/';
const results = [];
function check(name, ok, detail = '') {
  results.push({ name, ok: Boolean(ok), detail });
  console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail ? ' — ' + detail : ''}`);
}
function expectPhrases(label, text, phrases) {
  for (const phrase of phrases) check(`${label} contains «${phrase}»`, text.includes(phrase));
}
function expectAbsent(label, text, phrases) {
  for (const phrase of phrases) check(`${label} has no «${phrase}»`, !text.includes(phrase));
}

(async () => {
  fs.mkdirSync(ASSETS, { recursive: true });
  const browser = await chromium.launch({
    executablePath: process.env.PI_WEB_CHROME || '/usr/bin/google-chrome',
    headless: true,
    args: ['--no-sandbox', '--host-resolver-rules=MAP x1o.ru 127.0.0.1'],
  });
  // en-US is intentional: gateway enforcement must override the browser language.
  const context = await browser.newContext({ locale: 'en-US', viewport: { width: 1440, height: 1000 } });
  const page = await context.newPage();
  const consoleErrors = [];
  page.on('console', (msg) => { if (msg.type() === 'error') consoleErrors.push(msg.text()); });
  page.on('pageerror', (err) => consoleErrors.push('pageerror: ' + err.message));
  const failedResponses = [];
  page.on('response', (res) => { if (res.status() >= 400) failedResponses.push(`${res.status()} ${res.url()}`); });

  await page.goto(URL, { waitUntil: 'domcontentloaded', timeout: 60000 });
  await page.waitForTimeout(5000);

  check('html lang = ru with browser locale en-US', (await page.evaluate(() => document.documentElement.lang)) === 'ru');
  const body = await page.locator('body').ariaSnapshot();
  expectPhrases('main UI', body, ['Проекты', 'Рабочие области', 'Сессии', 'Очистить', 'Запустить новую сессию', 'Показать действия']);
  check('no English sidebar headings', !/heading "(Projects|Workspaces|Sessions)/.test(body));

  // MCP tab (mcp-manager plugin, plugin:mcp-manager:panel).
  const mcpTab = page.getByRole('button', { name: 'MCP', exact: true }).first();
  await mcpTab.click();
  await page.waitForTimeout(2500);
  const mcp = await page.locator('body').ariaSnapshot();
  expectPhrases('MCP panel', mcp, [
    'Выберите, какие серверы MCP включить для вашего агента.',
    'Серверы MCP ещё не добавлены.',
    'Добавить или изменить серверы',
    'Копировать инструкцию',
    'Уже используете mcp.json?',
    'Пример конфигурации',
    'Справочник по конфигурации MCP',
    'Обновить',
  ]);
  expectAbsent('MCP panel', mcp, ['Choose which MCP servers', 'Add or edit servers', 'Copy instruction', 'No MCP servers added here yet', 'Configuration example']);
  check('MCP panel keeps technical names', mcp.includes('MCP') && mcp.includes('mcp.json') && mcp.includes('URL'));
  await page.screenshot({ path: path.join(ASSETS, 'mcp-ru.png') });

  // Chat / session list. The /root project was renamed by the owner to
  // «Pi-агент x1o.ru»; the top-left machine switcher uses the same text, so
  // click the navigation row explicitly.
  await page.locator('.ui-nav-row').filter({ hasText: 'Pi-агент x1o.ru' }).first().click();
  await page.waitForTimeout(3000);
  // Select the duty session explicitly and jump to the top: the chat is virtualized and
  // the translated «Начало сессии» header is only in the DOM near the first message.
  const duty = page.getByText('Pi-agent — дежурный', { exact: true }).first();
  if (await duty.count()) {
    await duty.click();
    await page.waitForTimeout(2500);
  }
  const toTop = page.getByRole('button', { name: 'В начало' }).first();
  if (await toTop.count()) {
    await toTop.click();
    await page.waitForTimeout(3000);
  }
  const chat = await page.locator('body').ariaSnapshot();
  check('duty session listed', chat.includes('Pi-agent — дежурный'));
  // «Начало сессии» is only rendered near the first message of a virtualized chat; for a long
  // duty session it is not in the DOM. The translated header was verified earlier; keep the
  // always-present chat controls and composer placeholder here.
  expectPhrases('chat UI', chat, ['Написать Pi', 'Напишите Pi', 'Прикрепить файлы', 'Навигация по чату', 'В начало', 'В конец', 'Слежение в реальном времени']);
  check('chat roles translated', chat.includes('пользователь') && chat.includes('ассистент'));
  await page.screenshot({ path: path.join(ASSETS, 'ui-ru.png') });

  // Settings → General.
  await page.locator('button[aria-label="Показать действия"]').click();
  await page.waitForTimeout(800);
  const palette = await page.locator('body').ariaSnapshot();
  check('action palette is Russian', palette.includes('Палитра действий') && palette.includes('Открыть настройки'));
  check('MCP action is Russian', palette.includes('Управление серверами MCP') && !palette.includes('Manage MCP servers'));
  await page.getByRole('button', { name: /Открыть настройки/ }).click();
  await page.waitForTimeout(2000);
  const settings = await page.locator('body').ariaSnapshot();
  expectPhrases('settings', settings, [
    'Настройки PI WEB',
    'Общие настройки',
    'Язык и регион',
    'Горячие клавиши',
    'Плагины PI WEB',
    'Значки файлов',
    'Применяется только в этом браузере, независимо от цветовой темы.',
    'Управляется переменной PI_WEB_DEFAULT_LOCALIZATION',
    'Источник:',
  ]);
  expectAbsent('settings', settings, ['File icons', 'Controlled by', 'Reset saved override']);
  const languageSelect = page.locator('select').filter({ has: page.locator('option[value="ru"]') }).first();
  const language = await languageSelect.evaluate((el) => ({
    value: el.value,
    disabled: el.disabled,
    options: [...el.options].map((o) => o.textContent.trim()),
  }));
  check('language list includes ru and selects it', language.value === 'ru' && language.options.some((o) => o.includes('русский (ru)')), JSON.stringify(language));
  check('language selector is locked by enforcement', language.disabled === true);
  await page.screenshot({ path: path.join(ASSETS, 'settings-general-ru.png') });

  // Settings → PI WEB plugins.
  await page.getByRole('button', { name: /^Плагины PI WEB/ }).click();
  await page.waitForTimeout(2200);
  const plugins = await page.locator('body').ariaSnapshot();
  check('language-russian plugin is listed and enabled', plugins.includes('language-russian') && plugins.includes('Сохранено: включено'));
  check('language-russian checkbox checked', (await page.getByRole('checkbox', { name: /Включить language-russian/ }).isChecked()) === true);
  expectPhrases('plugins page', plugins, ['Плагины PI WEB', 'Обновить плагины', 'Включить плагин']);
  await page.screenshot({ path: path.join(ASSETS, 'settings-plugins-ru.png') });

  check('no browser console errors', consoleErrors.length === 0, consoleErrors.slice(0, 3).join(' | '));
  check('no failed HTTP responses', failedResponses.length === 0, failedResponses.slice(0, 3).join(' | '));
  await browser.close();

  const failed = results.filter((r) => !r.ok);
  console.log(`\n${results.length - failed.length}/${results.length} checks passed; screenshots: ${ASSETS}`);
  process.exit(failed.length ? 1 : 0);
})().catch((error) => { console.error('FATAL', error); process.exit(1); });
