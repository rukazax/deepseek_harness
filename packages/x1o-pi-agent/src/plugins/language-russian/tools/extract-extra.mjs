#!/usr/bin/env node
// Extracts message definitions for PI WEB namespaces that are registered by the
// installed PI WEB version but are absent from the bundled language-swedish
// catalogs. Writes tools/extra-sources.json ({namespace: {key: English text}}).
// Re-run after a PI WEB update; then translate the new keys and validate.
import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const TOOLS_DIR = path.dirname(new URL(import.meta.url).pathname);
const PLUGIN_DIR = path.resolve(TOOLS_DIR, '..');
const PI_WEB_DIR = process.env.PI_WEB_ROOT || '/usr/lib/node_modules/@jmfederico/pi-web';
const SV_CATALOGS = path.join(PI_WEB_DIR, 'dist/pi-web-plugins/language-swedish/catalogs.js');
const MAIN_BUNDLE = fs.readdirSync(path.join(PI_WEB_DIR, 'dist/client/assets')).find((f) => /^main-.*\.js$/.test(f));
const EXTRA_FILE = path.join(TOOLS_DIR, 'extra-sources.json');
const EXTRA_NS_FILE = path.join(TOOLS_DIR, 'extra-namespaces.json');

const sv = (await import(`${pathToFileURL(SV_CATALOGS).href}?v=${Date.now()}`)).default;
const svNamespaces = new Set(Object.keys(sv));

function findBalanced(s, openIndex) {
  let depth = 0;
  let quote = null;
  let esc = false;
  for (let i = openIndex; i < s.length; i += 1) {
    const c = s[i];
    if (quote) {
      if (esc) esc = false;
      else if (c === '\\') esc = true;
      else if (c === quote) quote = null;
      continue;
    }
    if (c === '"' || c === "'" || c === '`') { quote = c; continue; }
    if (c === '{') depth += 1;
    else if (c === '}') {
      depth -= 1;
      if (depth === 0) return s.slice(openIndex, i + 1);
    }
  }
  throw new Error('unbalanced object literal');
}

function findCallNames(expr) {
  const names = new Set();
  // Message factories appear as object values: key: y("English", "description").
  for (const m of expr.matchAll(/:\s*([A-Za-z_$][\w$]*)\s*\(/g)) names.add(m[1]);
  if (expr.includes('localization.message(')) names.add('localization');
  names.delete('localization');
  return [...names];
}

function escapeRegExp(value) {
  return value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

function extractObjectAt(s, braceIndex) {
  return findBalanced(s, braceIndex);
}

// External constants such as Wn.compactionCancelled or E.compacting are
// resolved from their object literals in the same bundle.
function resolveExternals(s, expr, regPos, helperNames) {
  const roots = new Set();
  for (const m of expr.matchAll(/(?:^|[^A-Za-z0-9_$])([A-Za-z_$][\w$]*)\.[A-Za-z_$][\w$]*/g)) roots.add(m[1]);
  const externals = {};
  for (const root of roots) {
    if (root === 'localization' || helperNames.has(root)) continue;
    const re = new RegExp(`(?:var |let |const )?${escapeRegExp(root)}\\s*=\\s*\\{`, 'g');
    let best = null;
    for (const m of s.matchAll(re)) if (m.index < regPos) best = m;
    if (!best) continue;
    try {
      const objExpr = extractObjectAt(s, best.index + best[0].length - 1);
      externals[root] = new Function(`"use strict"; return (${objExpr});`)();
    } catch { /* unresolved external */ }
  }
  return externals;
}

function evaluateMessageObject(expr, ctx) {
  // Evaluate a JS object literal containing message helper calls such as
  // y("English", "description"), e("English", "description"), Q(...),
  // localization.message(...). Unknown helper names get a generic message stub.
  const names = findCallNames(expr);
  const externals = ctx.externals ?? {};
  const externalNames = Object.keys(externals).filter((n) => !names.includes(n));
  const args = [...names, ...externalNames];
  const values = names.map(() => (message, description) => ({ message, description }));
  const externalValues = externalNames.map((n) => externals[n]);
  let fn;
  try {
    fn = new Function(...args, 'localization', `"use strict"; return (${expr});`);
  } catch (error) {
    return null;
  }
  const localization = { message: (message, description) => ({ message, description }) };
  let raw;
  try {
    raw = fn(...values, ...externalValues, localization);
  } catch (error) {
    return null;
  }
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return null;
  const out = {};
  for (const [key, value] of Object.entries(raw)) {
    if (typeof value === 'string') out[key] = value;
    else if (value && typeof value === 'object' && typeof value.message === 'string') out[key] = value.message;
    else return null;
  }
  return out;
}

function findMessageObject(s, varName, regPos) {
  const candidates = [];
  const re = new RegExp(`(?:var |let |const )?${escapeRegExp(varName)}\\s*=\\s*\\{`, 'g');
  for (const m of s.matchAll(re)) {
    if (m.index >= regPos) continue;
    const brace = m.index + m[0].length - 1;
    try {
      const expr = findBalanced(s, brace);
      const helperNames = new Set(findCallNames(expr));
      const externals = resolveExternals(s, expr, m.index, helperNames);
      const parsed = evaluateMessageObject(expr, { externals });
      if (parsed && Object.keys(parsed).length > 0) candidates.push({ pos: m.index, parsed });
    } catch { /* skip malformed */ }
  }
  if (candidates.length === 0) return null;
  // Prefer the candidate with the most message keys. Helper functions are
  // defined once per file; unrelated local variables with the same short name
  // (e.g. scheduled-tasks "t") either fail to evaluate or have fewer keys.
  candidates.sort((a, b) => Object.keys(b.parsed).length - Object.keys(a.parsed).length);
  return candidates[0].parsed;
}

const extra = {};
const sources = [];

function addSource(namespace, parsed) {
  if (Object.keys(parsed).length === 0) return;
  if (sv[namespace]) {
    const missing = {};
    for (const [key, value] of Object.entries(parsed)) if (!(key in sv[namespace])) missing[key] = value;
    if (Object.keys(missing).length === 0) return;
    extra[namespace] = { ...(extra[namespace] ?? {}), ...missing };
  } else {
    extra[namespace] = parsed;
  }
}

// 1. Core namespaces registered in the main client bundle.
{
  const file = path.join(PI_WEB_DIR, 'dist/client/assets', MAIN_BUNDLE);
  const s = fs.readFileSync(file, 'utf8');
  const re = /registerMessages\(\s*([`"'])([^`"']+)\1\s*,\s*([A-Za-z_$][\w$]*)/g;
  for (const m of s.matchAll(re)) {
    let namespace = m[2];
    // The core bundle keeps the themes catalog in namespace "themes" and the
    // host exposes it to plugin consumers as "plugin:themes:themes".
    if (namespace === 'themes') namespace = 'plugin:themes:themes';
    const parsed = findMessageObject(s, m[3], m.index);
    if (!parsed) { console.warn(`WARN: could not extract core ${namespace} (${m[3]})`); continue; }
    addSource(namespace, parsed);
    sources.push({ namespace, file, variable: m[3] });
  }
}

// 2. Bundled plugin packages: namespace is plugin:<pluginId>:<registerMessages ns>.
for (const base of ['dist/pi-web-plugins', 'dist/pi-packages']) {
  const baseDir = path.join(PI_WEB_DIR, base);
  if (!fs.existsSync(baseDir)) continue;
  for (const name of fs.readdirSync(baseDir)) {
    const dir = path.join(baseDir, name);
    const pkgFile = path.join(dir, 'package.json');
    if (!fs.existsSync(pkgFile)) continue;
    let pluginId;
    try {
      const pkg = JSON.parse(fs.readFileSync(pkgFile, 'utf8'));
      pluginId = pkg.piWeb?.plugins?.[0]?.id;
    } catch { continue; }
    if (!pluginId) continue;
    const jsFiles = [];
    const walk = (d) => {
      for (const entry of fs.readdirSync(d, { withFileTypes: true })) {
        const p = path.join(d, entry.name);
        if (entry.isDirectory()) walk(p);
        else if (p.endsWith('.js')) jsFiles.push(p);
      }
    };
    walk(dir);
    for (const file of jsFiles) {
      const s = fs.readFileSync(file, 'utf8');
      const re = /registerMessages\(\s*([`"'])([^`"']+)\1\s*,\s*([A-Za-z_$][\w$]*|\{)/g;
      for (const m of s.matchAll(re)) {
        const rawNs = m[2];
        const namespace = `plugin:${pluginId}:${rawNs}`;
        const arg = m[3];
        let expr;
        let variable = arg;
        if (arg === '{') {
          const brace = m.index + m[0].length - 1;
          expr = findBalanced(s, brace);
          variable = '<inline>';
        } else {
          // Locate the identifier right after the comma (regex may have matched the helper name).
          const tail = s.slice(m.index + m[0].indexOf(rawNs) + rawNs.length);
          void tail;
          const before = s.slice(m.index, m.index + m[0].length);
          variable = before.replace(/.*,\s*/, '').trim();
        }
        if (!expr) {
          const parsed = findMessageObject(s, variable, m.index);
          if (!parsed) {
            console.warn(`WARN: could not extract ${namespace} from ${path.relative(PI_WEB_DIR, file)}`);
            continue;
          }
          addSource(namespace, parsed);
        } else {
          const parsed = evaluateMessageObject(expr, {});
          if (!parsed) {
            console.warn(`WARN: could not evaluate inline ${namespace} from ${path.relative(PI_WEB_DIR, file)}`);
            continue;
          }
          addSource(namespace, parsed);
        }
        sources.push({ namespace, file: path.relative(PI_WEB_DIR, file), variable });
      }
    }
  }
  // The audio plugin's messages are registered via an inline object whose
  // values call localization.message(...). The generic scan above can also
  // extract it if the regex captures the inline "{"; handled there.
}

// 3. Message modules imported by plugin files (for example git.messages.js):
// parse the import and match registerMessages("<ns>", <imported var>) in the
// same file, then load the module's default export.
for (const base of ['dist/pi-web-plugins', 'dist/pi-packages']) {
  const baseDir = path.join(PI_WEB_DIR, base);
  if (!fs.existsSync(baseDir)) continue;
  for (const name of fs.readdirSync(baseDir)) {
    const dir = path.join(baseDir, name);
    const pkgFile = path.join(dir, 'package.json');
    if (!fs.existsSync(pkgFile)) continue;
    let pluginId;
    try { pluginId = JSON.parse(fs.readFileSync(pkgFile, 'utf8')).piWeb?.plugins?.[0]?.id; } catch { continue; }
    if (!pluginId) continue;
    const jsFiles = [];
    const walk = (d) => {
      for (const entry of fs.readdirSync(d, { withFileTypes: true })) {
        const p = path.join(d, entry.name);
        if (entry.isDirectory()) walk(p);
        else if (p.endsWith('.js') && !p.endsWith('.messages.js')) jsFiles.push(p);
      }
    };
    walk(dir);
    for (const file of jsFiles) {
      const s = fs.readFileSync(file, 'utf8');
      const imports = new Map();
      for (const m of s.matchAll(/import\s+([A-Za-z_$][\w$]*)\s+from\s+["'](\.[^"']+\.messages\.js)["']/g)) {
        imports.set(m[1], path.resolve(path.dirname(file), m[2]));
      }
      if (imports.size === 0) continue;
      for (const m of s.matchAll(/registerMessages\(\s*([`"'])([^`"']+)\1\s*,\s*([A-Za-z_$][\w$]*)/g)) {
        const modFile = imports.get(m[3]);
        if (!modFile || !fs.existsSync(modFile)) continue;
        const namespace = `plugin:${pluginId}:${m[2]}`;
        let mod;
        try { mod = await import(`${pathToFileURL(modFile).href}?v=${Date.now()}`); } catch (error) {
          console.warn(`WARN: could not import ${path.relative(PI_WEB_DIR, modFile)}: ${error.message}`);
          continue;
        }
        const defs = mod.default;
        if (!defs || typeof defs !== 'object') continue;
        const parsed = {};
        let valid = true;
        for (const [key, value] of Object.entries(defs)) {
          if (value && typeof value === 'object' && typeof value.message === 'string') parsed[key] = value.message;
          else { valid = false; break; }
        }
        if (!valid || Object.keys(parsed).length === 0) continue;
        addSource(namespace, parsed);
      }
    }
  }
}

// 3. Explicit fallback for audio if generic extraction missed its inline object
// (registerMessages("preview", { ... }) spans multiple lines).
if (!extra['plugin:pi-web.audio:preview']) {
  const file = path.join(PI_WEB_DIR, 'dist/pi-web-plugins/audio/pi-web-plugin.js');
  if (fs.existsSync(file)) {
    const s = fs.readFileSync(file, 'utf8');
    const m = /registerMessages\(\s*["']preview["']\s*,\s*\{/.exec(s);
    if (m) {
      const brace = m.index + m[0].length - 1;
      const parsed = evaluateMessageObject(findBalanced(s, brace), {});
      if (parsed) {
        addSource('plugin:pi-web.audio:preview', parsed);
        sources.push({ namespace: 'plugin:pi-web.audio:preview', file: path.relative(PI_WEB_DIR, file), variable: '<inline>' });
      }
    }
  }
}

// Sort namespaces for deterministic output.
const sorted = Object.fromEntries(Object.keys(extra).sort().map((ns) => [ns, extra[ns]]));
fs.writeFileSync(EXTRA_FILE, JSON.stringify(sorted, null, 2) + '\n');
fs.writeFileSync(EXTRA_NS_FILE, JSON.stringify(Object.keys(sorted), null, 2) + '\n');
let total = 0;
for (const [ns, obj] of Object.entries(sorted)) total += Object.keys(obj).length;
console.log(`extracted ${Object.keys(sorted).length} extra namespaces, ${total} keys`);
for (const [ns, obj] of Object.entries(sorted)) console.log(`  ${ns}: ${Object.keys(obj).length}`);
