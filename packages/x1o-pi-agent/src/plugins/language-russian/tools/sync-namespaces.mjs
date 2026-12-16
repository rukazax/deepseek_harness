#!/usr/bin/env node
// Regenerates pi-web-plugin.js with the exact namespace list from PI WEB's
// bundled language-swedish plugin. Run after a PI WEB update that changes the
// namespace inventory, then run tools/validate.mjs.
import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const TOOLS_DIR = path.dirname(new URL(import.meta.url).pathname);
const PLUGIN_DIR = path.resolve(TOOLS_DIR, '..');
const PI_WEB_DIR = process.env.PI_WEB_ROOT || '/usr/lib/node_modules/@jmfederico/pi-web';
const SV_PLUGIN = path.join(PI_WEB_DIR, 'dist/pi-web-plugins/language-swedish/pi-web-plugin.js');
const RU_PLUGIN = path.join(PLUGIN_DIR, 'pi-web-plugin.js');
const EXTRA_NS = path.join(PLUGIN_DIR, 'tools/extra-namespaces.json');

const svPlugin = (await import(`${pathToFileURL(SV_PLUGIN).href}?v=${Date.now()}`)).default;
const calls = [];
svPlugin.activate({ localization: { registerCatalog(entry) { calls.push(entry); } } });
const namespaces = calls.map((entry) => entry.namespace || entry.id);
if (namespaces.length === 0) throw new Error('No namespaces discovered in language-swedish plugin');
// Extra namespaces extracted from the installed PI WEB bundles because
// language-swedish does not ship them (mcp-manager, audio, scheduled-tasks,
// new core namespaces).
if (fs.existsSync(EXTRA_NS)) {
  for (const ns of JSON.parse(fs.readFileSync(EXTRA_NS, 'utf8'))) {
    if (!namespaces.includes(ns)) namespaces.push(ns);
  }
}

const lines = [
  '// Russian language pack for PI WEB (browser-only plugin).',
  '// Registers all message namespaces eagerly; Russian text loads lazily.',
  '// Namespace list is synced from language-swedish by tools/sync-namespaces.mjs.',
  'const namespaces = [',
  ...namespaces.map((ns) => `    ${JSON.stringify(ns)},`),
  '];',
  'const plugin = {',
  '    apiVersion: 5,',
  '    name: "Русский / Russian",',
  '    activate: ({ localization }) => {',
  '        if (localization === undefined)',
  '            throw new Error("Russian requires a localization-capable PI WEB host");',
  '        for (const namespace of namespaces) {',
  '            localization.registerCatalog({',
  '                id: namespace,',
  '                namespace,',
  '                locale: "ru",',
  '                load: async () => {',
  '                    const { default: catalogs } = await import("./catalogs.js");',
  '                    const catalog = catalogs[namespace];',
  '                    if (catalog === undefined)',
  '                        throw new Error(`Missing Russian catalog: ${namespace}`);',
  '                    return catalog;',
  '                },',
  '            });',
  '        }',
  '        return { contributions: {} };',
  '    },',
  '};',
  'export default plugin;',
  '',
];
fs.writeFileSync(RU_PLUGIN, lines.join('\n'));
console.log(`wrote ${RU_PLUGIN} with ${namespaces.length} namespaces`);
