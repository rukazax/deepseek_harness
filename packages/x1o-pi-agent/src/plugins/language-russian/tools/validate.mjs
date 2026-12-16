#!/usr/bin/env node
// Full acceptance validation for the Russian PI WEB language pack.
// Reference = 64 language-swedish namespaces/1836 keys + extra namespaces and
// keys extracted from the installed PI WEB bundles (tools/extra-sources.json).
// Runs without network access and writes tools/validation-report.json.
import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { compareMessages, hasPlural, parseMessage } from './icu-check.mjs';

const TOOLS_DIR = path.dirname(new URL(import.meta.url).pathname);
const PLUGIN_DIR = path.resolve(TOOLS_DIR, '..');
const PI_WEB_DIR = process.env.PI_WEB_ROOT || '/usr/lib/node_modules/@jmfederico/pi-web';
const SV_DIR = path.join(PI_WEB_DIR, 'dist/pi-web-plugins/language-swedish');
const SV_CATALOGS = path.join(SV_DIR, 'catalogs.js');
const RU_CATALOGS = path.join(PLUGIN_DIR, 'catalogs.js');
const RU_PLUGIN = path.join(PLUGIN_DIR, 'pi-web-plugin.js');
const PACKAGE_JSON = path.join(PLUGIN_DIR, 'package.json');
const EXTRA_FILE = path.join(TOOLS_DIR, 'extra-sources.json');
const REPORT_FILE = path.join(TOOLS_DIR, 'validation-report.json');
const INTL_PATH = path.join(PI_WEB_DIR, 'node_modules/intl-messageformat/index.js');

const errors = [];
const fail = (message) => errors.push(message);
const asTag = (name) => (chunks) => `<${name}>${chunks.join('')}</${name}>`;

function loadCatalog(file, tag) {
  return import(`${pathToFileURL(file).href}?v=${Date.now()}-${tag}`).then((mod) => mod.default);
}
function rawPlaceholders(text) {
  return (text.match(/\{[A-Za-z_][A-Za-z0-9_]*\}/g) || []).sort();
}
function rawTags(text) {
  return (text.match(/<\/?(?:code|strong|isolate|key|name|codeTag|nameTag)>|&(?:lt|gt|amp|quot);/g) || []).sort();
}
function cyrillicCount(text) {
  return (text.match(/[А-Яа-яЁё]/g) || []).length;
}
function isIcuMessage(text) {
  const ast = parseMessage(text);
  let found = false;
  const walk = (nodes) => {
    for (const node of nodes) {
      if ([2, 3, 4, 5, 6].includes(node.type)) found = true;
      if (node.type === 8) walk(node.children);
      if (node.options) for (const option of Object.values(node.options)) walk(option.value);
    }
  };
  walk(ast);
  return found;
}
function astMeta(text) {
  const ast = parseMessage(text);
  const tags = new Set();
  const vars = new Map();
  const walk = (nodes) => {
    for (const node of nodes) {
      if (node.type === 8) {
        tags.add(node.value);
        walk(node.children);
      }
      if ([1, 2, 3, 4, 5, 6].includes(node.type)) {
        const kind = node.type === 2 || node.type === 6 ? 'number' : node.type === 3 || node.type === 4 ? 'date' : node.type === 5 ? 'select' : 'string';
        const prev = vars.get(node.value);
        if (!prev) vars.set(node.value, { kind, options: node.type === 5 ? Object.keys(node.options) : [] });
        else if (node.type === 5) prev.options = Object.keys(node.options);
      }
      if (node.options) for (const option of Object.values(node.options)) walk(option.value);
    }
  };
  walk(ast);
  return { tags: [...tags], vars };
}
function countAllPluralNodes(text) {
  const ast = parseMessage(text);
  let count = 0;
  let extraRu = 0;
  const walk = (nodes) => {
    for (const node of nodes) {
      if (node.type === 6) {
        count += 1;
        extraRu += Object.keys(node.options).filter((k) => ['few', 'many', 'zero'].includes(k)).length;
      }
      if (node.type === 8) walk(node.children);
      if (node.options) for (const option of Object.values(node.options)) walk(option.value);
    }
  };
  walk(ast);
  return { pluralNodes: count, extraRuForms: extraRu };
}

const sv = await loadCatalog(SV_CATALOGS, 'sv');
const ru = await loadCatalog(RU_CATALOGS, 'ru');
const extras = JSON.parse(fs.readFileSync(EXTRA_FILE, 'utf8'));
const { IntlMessageFormat } = await import(pathToFileURL(INTL_PATH).href);

const svNamespaces = Object.keys(sv);
const newNamespaces = Object.keys(extras).filter((ns) => !(ns in sv));
const allNamespaces = [...svNamespaces, ...newNamespaces];
const ruNamespaces = Object.keys(ru);
const entries = [];
let extraKeyCount = 0;
for (const ns of svNamespaces) {
  for (const key of Object.keys(sv[ns])) entries.push({ ns, key, source: sv[ns][key], lang: 'sv' });
}
for (const ns of Object.keys(extras)) {
  for (const key of Object.keys(extras[ns])) {
    if (ns in sv && key in sv[ns]) continue;
    entries.push({ ns, key, source: extras[ns][key], lang: 'en' });
    extraKeyCount += 1;
  }
}
const expectedKeys = (ns) => {
  const keys = [];
  if (sv[ns]) keys.push(...Object.keys(sv[ns]));
  for (const key of Object.keys(extras[ns] ?? {})) if (!(sv[ns] && key in sv[ns])) keys.push(key);
  return keys;
};
const extraMeta = Object.fromEntries(Object.keys(extras).map((ns) => [ns, Object.keys(extras[ns]).length]));

// 1. Namespaces and keys.
if (svNamespaces.length !== 64) fail(`source has ${svNamespaces.length} Swedish namespaces, expected 64`);
if (ruNamespaces.length !== allNamespaces.length) fail(`namespace count ${ruNamespaces.length} != ${allNamespaces.length}`);
for (const ns of allNamespaces) {
  if (!(ns in ru)) { fail(`missing namespace ${ns}`); continue; }
  const expected = expectedKeys(ns);
  const actual = Object.keys(ru[ns]);
  for (const key of expected) if (!(key in ru[ns])) fail(`${ns}: missing key ${key}`);
  for (const key of actual) if (!expected.includes(key)) fail(`${ns}: extra key ${key}`);
  if (expected.length !== actual.length) fail(`${ns}: key count ${actual.length} != ${expected.length}`);
}
for (const ns of ruNamespaces) if (!allNamespaces.includes(ns)) fail(`extra namespace ${ns}`);
const swedishKeyCount = Object.values(sv).reduce((sum, obj) => sum + Object.keys(obj).length, 0);
if (swedishKeyCount !== 1836) fail(`Swedish total keys ${swedishKeyCount} != 1836`);
if (entries.length !== swedishKeyCount + extraKeyCount) fail(`combined entries ${entries.length} mismatch`);

// 2. Per-entry structural checks.
const identical = [];
const latinOnly = [];
const lowCyrillic = [];
const preview = [];
let entriesChecked = 0;
let entriesWithCyrillic = 0;
let swedishChecked = 0;
let extraChecked = 0;
let placeholderEntries = 0;
let tagEntries = 0;
let icuEntries = 0;
let pluralEntries = 0;
let sourcePluralNodes = 0;
let extraRuPluralForms = 0;
let formattedMessages = 0;
let formatRuns = 0;

for (const entry of entries) {
  const { ns, key, source, lang } = entry;
  const id = `${ns}.${key}`;
  const ruText = ru[ns]?.[key];
  entriesChecked += 1;
  if (lang === 'sv') swedishChecked += 1; else extraChecked += 1;
  if (typeof ruText !== 'string' || ruText.trim() === '') {
    fail(`${id}: empty or non-string translation`);
    continue;
  }
  if (ruText === source) identical.push(id);
  if (!/[А-Яа-яЁё]/.test(ruText)) latinOnly.push(id);
  else entriesWithCyrillic += 1;
  const cyr = cyrillicCount(ruText);
  const letters = (ruText.match(/[A-Za-zА-Яа-яЁё]/g) || []).length;
  if (letters > 0 && cyr / letters < 0.25) lowCyrillic.push({ id, source, ru: ruText, lang });

  const cmp = compareMessages(source, ruText);
  if (!cmp.ok) fail(`${id}: ${cmp.reasons.join('; ')}`);

  const hasIcu = isIcuMessage(source);
  if (hasIcu) icuEntries += 1;
  else {
    const a = rawPlaceholders(source);
    const b = rawPlaceholders(ruText);
    if (JSON.stringify(a) !== JSON.stringify(b)) fail(`${id}: placeholder multiset differs (source ${JSON.stringify(a)}, ru ${JSON.stringify(b)})`);
    if (a.length > 0) placeholderEntries += 1;
  }
  const ta = rawTags(source);
  const tb = rawTags(ruText);
  if (JSON.stringify(ta) !== JSON.stringify(tb)) fail(`${id}: tag multiset differs (source ${JSON.stringify(ta)}, ru ${JSON.stringify(tb)})`);
  if (ta.length > 0) tagEntries += 1;

  if (hasPlural(source)) {
    pluralEntries += 1;
    const meta = countAllPluralNodes(ruText);
    sourcePluralNodes += meta.pluralNodes;
    extraRuPluralForms += meta.extraRuForms;
  }

  try {
    const { tags, vars } = astMeta(ruText);
    const tagFns = Object.fromEntries(tags.map((t) => [t, asTag(t)]));
    const formatter = new IntlMessageFormat(ruText, 'ru', undefined, {
      formatters: {
        getNumberFormat: (loc, opts) => new Intl.NumberFormat(loc, opts),
        getDateTimeFormat: (loc, opts) => new Intl.DateTimeFormat(loc, opts),
        getPluralRules: (loc, opts) => new Intl.PluralRules(loc, opts),
      },
    });
    const base = {};
    for (const t of tags) base[t] = asTag(t);
    for (const [name, info] of vars) {
      if (info.kind === 'number') base[name] = 2;
      else if (info.kind === 'date') base[name] = new Date(0);
      else if (info.kind === 'select') base[name] = info.options.includes('other') ? 'other' : info.options[0];
      else base[name] = 'X';
    }
    const runs = [{ ...base }];
    for (const [name, info] of vars) {
      if (info.kind === 'number') {
        for (const value of [0, 1, 2, 3, 5, 11, 21, 22, 25, 101, 1.5]) runs.push({ ...base, [name]: value });
      } else if (info.kind === 'select') {
        for (const value of info.options) runs.push({ ...base, [name]: value });
      }
    }
    for (const values of runs) {
      const out = formatter.format(values);
      formatRuns += 1;
      if (typeof out !== 'string' || out === '') fail(`${id}: formatted output is empty for ${JSON.stringify(values)}`);
      if (out.includes('undefined') || out.includes('NaN')) fail(`${id}: formatted output contains undefined/NaN: ${out}`);
    }
    formattedMessages += 1;
  } catch (error) {
    fail(`${id}: runtime format failed: ${error.message}`);
  }

  if (ruText === source || (!/[А-Яа-яЁё]/.test(ruText) && letters > 0) || lowCyrillic.some((x) => x.id === id)) {
    preview.push({ id, source, ru: ruText, lang });
  }
}

// 3. Plugin module and package.json.
let pluginNamespaces = [];
let pluginCatalogsOk = false;
try {
  const pkg = JSON.parse(fs.readFileSync(PACKAGE_JSON, 'utf8'));
  if (pkg.name !== '@pi-web/language-russian-plugin') fail(`package.json name is ${pkg.name}`);
  if (pkg.private !== true) fail('package.json private is not true');
  const entry = pkg.piWeb?.plugins?.[0];
  if (!entry || entry.id !== 'language-russian') fail('package.json piWeb.plugins[0].id is not language-russian');
  else {
    if (entry.defaultEnabled !== false) fail('plugin defaultEnabled is not false');
    if (entry.browserRoot !== '.') fail('plugin browserRoot is not "."');
    if (entry.module !== 'pi-web-plugin.js') fail('plugin module is not pi-web-plugin.js');
  }
  const plugin = (await import(`${pathToFileURL(RU_PLUGIN).href}?v=${Date.now()}`)).default;
  if (plugin.apiVersion !== 5) fail(`plugin apiVersion is ${plugin.apiVersion}`);
  if (plugin.name !== 'Русский / Russian') fail(`plugin name is ${JSON.stringify(plugin.name)}`);
  const calls = [];
  const localization = { registerCatalog(entry) { calls.push(entry); } };
  const result = plugin.activate({ localization });
  if (!result || typeof result !== 'object') fail('plugin activate did not return an object');
  const svPlugin = (await import(`${pathToFileURL(path.join(SV_DIR, 'pi-web-plugin.js')).href}?v=${Date.now()}`)).default;
  const svCalls = [];
  svPlugin.activate({ localization: { registerCatalog(entry) { svCalls.push(entry); } } });
  pluginNamespaces = calls.map((c) => c.namespace || c.id);
  const expectedPluginNamespaces = [...svCalls.map((c) => c.namespace || c.id), ...newNamespaces];
  if (JSON.stringify(pluginNamespaces) !== JSON.stringify(expectedPluginNamespaces)) fail(`plugin namespace list differs from expected (sv + extra): got ${pluginNamespaces.length}, expected ${expectedPluginNamespaces.length}`);
  if (calls.length !== allNamespaces.length) fail(`plugin registers ${calls.length} catalogs, expected ${allNamespaces.length}`);
  for (const call of calls) {
    if (call.locale !== 'ru') fail(`${call.id}: locale is ${call.locale}`);
    if (call.id !== call.namespace) fail(`${call.id}: id/namespace mismatch`);
    const catalog = await call.load();
    const expected = expectedKeys(call.namespace);
    if (!catalog || typeof catalog !== 'object') {
      fail(`${call.namespace}: load() did not return a catalog`);
      continue;
    }
    if (JSON.stringify(Object.keys(catalog)) !== JSON.stringify(expected)) fail(`${call.namespace}: catalog keys differ from expected source keys`);
  }
  pluginCatalogsOk = true;
} catch (error) {
  fail(`plugin module check failed: ${error.message}`);
}

// 4. Summary.
const report = {
  checked_at: new Date().toISOString(),
  piWebRoot: PI_WEB_DIR,
  namespaces: {
    swedish: svNamespaces.length,
    extra: newNamespaces.length,
    maybe_existing_with_extra_keys: Object.keys(extras).filter((ns) => ns in sv).length,
    total: allNamespaces.length,
    russian: ruNamespaces.length,
  },
  keys: {
    swedish: swedishKeyCount,
    extra: extraKeyCount,
    total: entries.length,
    checked: entriesChecked,
    swedish_checked: swedishChecked,
    extra_checked: extraChecked,
  },
  extra_sources: extraMeta,
  cyrillic: { entries_with_cyrillic: entriesWithCyrillic, total: entriesChecked, share_percent: Number((entriesWithCyrillic / entriesChecked * 100).toFixed(2)) },
  placeholders: { checked_entries_with_simple_placeholders: placeholderEntries },
  tags: { checked_entries_with_tags: tagEntries },
  icu: { icu_entries: icuEntries, plural_entries: pluralEntries, plural_nodes_in_ru: sourcePluralNodes, extra_russian_plural_forms_added: extraRuPluralForms },
  runtime_format: { messages_formatted: formattedMessages, formatting_runs: formatRuns },
  plugin: { package_json_ok: true, namespaces_registered: pluginNamespaces.length, catalogs_loaded_ok: pluginCatalogsOk },
  identical_to_source: identical,
  latin_only: latinOnly,
  low_cyrillic: lowCyrillic,
  errors,
  preview,
};
fs.writeFileSync(REPORT_FILE, JSON.stringify(report, null, 2) + '\n');

console.log('=== Russian PI WEB catalog validation ===');
console.log(`namespaces: ${allNamespaces.length} total = ${svNamespaces.length} Swedish + ${newNamespaces.length} new extra (ru ${ruNamespaces.length}); extra keys in existing namespaces: ${Object.keys(extras).filter((ns) => ns in sv).length}`);
console.log(`keys: ${entries.length} total = ${swedishKeyCount} Swedish + ${extraKeyCount} extra (checked ${entriesChecked})`);
console.log(`Cyrillic entries: ${entriesWithCyrillic}/${entriesChecked} (${report.cyrillic.share_percent}%)`);
console.log(`simple-placeholder entries: ${placeholderEntries}; tag entries: ${tagEntries}; ICU entries: ${icuEntries}; plural entries: ${pluralEntries}; added Russian plural forms: ${extraRuPluralForms}`);
console.log(`runtime formatting: ${formattedMessages} messages, ${formatRuns} runs; plugin: ${pluginNamespaces.length} namespaces, catalogs ok=${pluginCatalogsOk}`);
console.log(`identical to source: ${identical.length}; latin-only: ${latinOnly.length}; low-cyrillic: ${lowCyrillic.length}`);
if (identical.length) console.log('identical:', identical.join(', '));
if (latinOnly.length) console.log('latin-only:', latinOnly.join(', '));
console.log(`errors: ${errors.length}`);
for (const error of errors.slice(0, 60)) console.log('  ERROR:', error);
if (errors.length) {
  console.log(`FAILED: ${errors.length} error(s); report: ${REPORT_FILE}`);
  process.exit(1);
}
console.log(`OK: report written to ${REPORT_FILE}`);
