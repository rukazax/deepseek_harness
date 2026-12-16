#!/usr/bin/env node
// ICU/tag-aware validation for the Russian PI WEB localization.
// Uses the ICU parser shipped with PI WEB (no extra dependencies installed).
//
// CLI: reads a JSON array of {"id","sv","ru"} from stdin and prints
//      {"id": {"ok": bool, "reasons": [...]}} to stdout.
import { createRequire } from 'node:module';
import fs from 'node:fs';
import path from 'node:path';

const require = createRequire(import.meta.url);

function resolveParser() {
  const candidates = [];
  if (process.env.PI_WEB_ROOT) {
    candidates.push(path.join(process.env.PI_WEB_ROOT, 'node_modules', '@formatjs', 'icu-messageformat-parser'));
  }
  if (process.env.PI_WEB_NODE_MODULES) {
    candidates.push(path.join(process.env.PI_WEB_NODE_MODULES, '@formatjs', 'icu-messageformat-parser'));
  }
  candidates.push('/usr/lib/node_modules/@jmfederico/pi-web/node_modules/@formatjs/icu-messageformat-parser');
  for (const candidate of candidates) {
    if (fs.existsSync(candidate)) return require(candidate);
  }
  throw new Error('Cannot find @formatjs/icu-messageformat-parser; set PI_WEB_ROOT or PI_WEB_NODE_MODULES');
}

const { parse } = resolveParser();
const RU_EXTRA_PLURAL = new Set(['few', 'many', 'zero']);

function parseOrThrow(text, label) {
  try {
    return parse(text, { ignoreTag: false });
  } catch (error) {
    throw new Error(`${label} ICU parse error: ${error.message}`);
  }
}

function normNodes(nodes) {
  const out = [];
  for (const node of nodes) {
    if (node.type === 0) continue; // literal text — translated, not structure
    out.push(normNode(node));
  }
  return out;
}

function normOptions(options) {
  const out = {};
  for (const key of Object.keys(options).sort()) out[key] = normNodes(options[key].value);
  return out;
}

function normNode(node) {
  switch (node.type) {
    case 1: return { t: 'arg', value: node.value };
    case 2: return { t: 'number', value: node.value, style: node.style ?? null };
    case 3: return { t: 'date', value: node.value, style: node.style ?? null };
    case 4: return { t: 'time', value: node.value, style: node.style ?? null };
    case 5: return { t: 'select', value: node.value, options: normOptions(node.options) };
    case 6: return { t: 'plural', value: node.value, options: normOptions(node.options), offset: node.offset ?? 0 };
    case 7: return { t: 'pound' };
    case 8: return { t: 'tag', value: node.value, children: normNodes(node.children) };
    default: return { t: 'unknown', nodeType: node.type, value: node.value ?? null };
  }
}

function countPounds(nodes) {
  let n = 0;
  for (const node of nodes) {
    if (node.type === 7) n += 1;
    if (node.type === 8) n += countPounds(node.children);
    if (node.options) for (const option of Object.values(node.options)) n += countPounds(option.value);
  }
  return n;
}

function hasText(nodes) {
  for (const node of nodes) {
    if (node.type === 0 && node.value.trim() !== '') return true;
    if (node.type === 8 && hasText(node.children)) return true;
    if (node.options) for (const option of Object.values(node.options)) if (hasText(option.value)) return true;
  }
  return false;
}

function compareNodes(svNodes, ruNodes, where, reasons, options = {}) {
  const a = svNodes.filter((n) => n.type !== 0);
  const b = ruNodes.filter((n) => n.type !== 0);
  if (a.length !== b.length) {
    reasons.push(`${where}: non-text node count differs (sv ${a.length}, ru ${b.length})`);
    return;
  }
  for (let i = 0; i < a.length; i += 1) compareNode(a[i], b[i], `${where}[${i}]`, reasons, options);
}

function compareNode(sv, ru, where, reasons, options) {
  if (sv.type !== ru.type) {
    reasons.push(`${where}: node type differs (sv ${sv.type}, ru ${ru.type})`);
    return;
  }
  switch (sv.type) {
    case 1:
      if (sv.value !== ru.value) reasons.push(`${where}: argument name differs (sv {${sv.value}}, ru {${ru.value}})`);
      return;
    case 2:
    case 3:
    case 4:
      if (sv.value !== ru.value) reasons.push(`${where}: argument name differs (sv {${sv.value}}, ru {${ru.value}})`);
      if (JSON.stringify(sv.style ?? null) !== JSON.stringify(ru.style ?? null)) reasons.push(`${where}: argument style differs (sv ${JSON.stringify(sv.style)}, ru ${JSON.stringify(ru.style)})`);
      return;
    case 7:
      return;
    case 8:
      if (sv.value !== ru.value) reasons.push(`${where}: tag differs (sv <${sv.value}>, ru <${ru.value}>)`);
      compareNodes(sv.children, ru.children, `${where}<${sv.value}>`, reasons, options);
      return;
    case 5: {
      if (sv.value !== ru.value) reasons.push(`${where}: select variable differs (sv {${sv.value}}, ru {${ru.value}})`);
      const svKeys = Object.keys(sv.options).sort();
      const ruKeys = Object.keys(ru.options).sort();
      for (const key of svKeys) {
        if (!(key in ru.options)) reasons.push(`${where}: select branch "${key}" missing in ru`);
        else compareNodes(sv.options[key].value, ru.options[key].value, `${where}.${key}`, reasons, options);
      }
      for (const key of ruKeys) {
        if (!(key in sv.options)) reasons.push(`${where}: unexpected select branch "${key}" in ru`);
      }
      return;
    }
    case 6: {
      if (sv.value !== ru.value) reasons.push(`${where}: plural variable differs (sv {${sv.value}}, ru {${ru.value}})`);
      if ((sv.offset ?? 0) !== (ru.offset ?? 0)) reasons.push(`${where}: plural offset differs`);
      const svKeys = Object.keys(sv.options).sort();
      const ruKeys = Object.keys(ru.options).sort();
      for (const key of svKeys) {
        if (!(key in ru.options)) {
          reasons.push(`${where}: plural branch "${key}" missing in ru`);
          continue;
        }
        const svBranch = sv.options[key].value;
        const ruBranch = ru.options[key].value;
        if (hasText(svBranch) && !hasText(ruBranch)) reasons.push(`${where}.${key}: ru branch has no text`);
        compareNodes(svBranch, ruBranch, `${where}.${key}`, reasons, options);
      }
      // Count-based Russian plurals need one/few/many/other. Sources without a
      // singular branch (e.g. "{more, plural, =0 {} other {, +# more}}") keep
      // their own selector set and are not forced into Russian plural forms.
      if (options.requireRuPluralForms && sv.options.one) {
        for (const key of ['one', 'few', 'many', 'other']) {
          if (!(key in ru.options)) reasons.push(`${where}: Russian plural form "${key}" missing in ru`);
        }
      }
      const svOtherPounds = sv.options.other ? countPounds(sv.options.other.value) : 0;
      for (const key of ruKeys) {
        if (key in sv.options) continue;
        if (!options.allowExtraPlural || !RU_EXTRA_PLURAL.has(key)) {
          reasons.push(`${where}: unexpected plural branch "${key}" in ru`);
          continue;
        }
        const branch = ru.options[key].value;
        if (!hasText(branch)) reasons.push(`${where}.${key}: extra ru plural branch has no text`);
        if (svOtherPounds > 0 && countPounds(branch) === 0) {
          reasons.push(`${where}.${key}: extra ru plural branch lost the # placeholder`);
        }
      }
      return;
    }
    default:
      reasons.push(`${where}: unsupported ICU node type ${sv.type}`);
  }
}

function entities(text) {
  return (text.match(/&(?:[a-z]+|#\d+|#x[0-9a-f]+);/gi) || []).sort();
}

/** Parse a message with PI WEB's ICU parser (tags kept as tag nodes). */
export function parseMessage(text) {
  return parseOrThrow(text, 'message');
}

/** Compare a Swedish source message and its Russian translation. */
export function compareMessages(svText, ruText) {
  const reasons = [];
  let svAst;
  let ruAst;
  try {
    svAst = parseOrThrow(svText, 'sv');
    ruAst = parseOrThrow(ruText, 'ru');
  } catch (error) {
    return { ok: false, reasons: [error.message] };
  }
  compareNodes(svAst, ruAst, 'root', reasons, { allowExtraPlural: true, requireRuPluralForms: true });
  const svEnt = entities(svText);
  const ruEnt = entities(ruText);
  if (JSON.stringify(svEnt) !== JSON.stringify(ruEnt)) {
    reasons.push(`HTML entities differ (sv ${JSON.stringify(svEnt)}, ru ${JSON.stringify(ruEnt)})`);
  }
  return { ok: reasons.length === 0, reasons };
}

/** Extract argument variables and their ICU kinds for runtime formatting tests. */
export function collectVariables(text) {
  const ast = parseOrThrow(text, 'ru');
  const variables = new Map();
  const walk = (nodes) => {
    for (const node of nodes) {
      if (node.type >= 1 && node.type <= 6) {
        const kind = node.type === 2 || node.type === 6 ? 'number' : node.type === 3 || node.type === 4 ? 'date' : node.type === 5 ? 'select' : 'string';
        if (!variables.has(node.value)) variables.set(node.value, kind);
      }
      if (node.type === 8) walk(node.children);
      if (node.options) for (const option of Object.values(node.options)) walk(option.value);
    }
  };
  walk(ast);
  return Object.fromEntries(variables);
}

/** True if a message contains plural branches (for plural sample testing). */
export function hasPlural(text) {
  const ast = parseOrThrow(text, 'ru');
  let found = false;
  const walk = (nodes) => {
    for (const node of nodes) {
      if (node.type === 6) found = true;
      if (node.type === 8) walk(node.children);
      if (node.options) for (const option of Object.values(node.options)) walk(option.value);
    }
  };
  walk(ast);
  return found;
}

if (import.meta.url === `file://${process.argv[1]}`) {
  const input = fs.readFileSync(0, 'utf8');
  const items = JSON.parse(input);
  const output = {};
  for (const item of items) output[item.id] = compareMessages(item.sv, item.ru);
  process.stdout.write(JSON.stringify(output));
}
