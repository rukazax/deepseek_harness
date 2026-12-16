#!/usr/bin/env python3
"""Translate PI WEB's Swedish UI catalog into Russian.

Source of truth: PI WEB's bundled `language-swedish` catalog (64 namespaces,
1836 keys). Spanish is passed along as a disambiguation hint for the model.
The result is written to `../catalogs.js` as an ES module.

Secrets are read from /run/x1o/secrets.env (mode 600) without printing their
values. Environment variables override the file. Supported providers:
  zai           Z.ai coding endpoint, glm-5.3-flash (thinking disabled)
  deepseek      DeepSeek official API, deepseek-flash (thinking disabled)
  deepseek-chat DeepSeek official API, deepseek-chat
  auto          zai first; failed items are retried with deepseek-flash

Usage:
  python3 tools/translate.py                       # translate missing + generate
  python3 tools/translate.py --batch-size 60 --concurrency 4
  python3 tools/translate.py --generate-only       # validate cache + write catalogs.js
  python3 tools/translate.py --force --ids core.settingsGeneral.x
  python3 tools/translate.py --namespaces core.settingsGeneral,core.settingsPlugins

The cache is tools/translations.ru.json; it is saved after every finished batch,
so an interrupted run resumes where it stopped.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
PLUGIN_DIR = TOOLS_DIR.parent
PI_WEB_DIR = Path(os.environ.get("PI_WEB_ROOT", "/usr/lib/node_modules/@jmfederico/pi-web"))
SV_CATALOGS = PI_WEB_DIR / "dist/pi-web-plugins/language-swedish/catalogs.js"
ES_CATALOGS = PI_WEB_DIR / "dist/pi-web-plugins/language-spanish/catalogs.js"
SECRETS_FILE = Path(os.environ.get("PI_WEB_SECRETS_FILE", "/run/x1o/secrets.env"))
CACHE_FILE = TOOLS_DIR / "translations.ru.json"
REPORT_FILE = TOOLS_DIR / "translation-report.json"
FAILED_FILE = TOOLS_DIR / "failed.json"
CATALOGS_OUT = PLUGIN_DIR / "catalogs.js"
ICU_CHECK = TOOLS_DIR / "icu-check.mjs"
EXTRA_SOURCES = TOOLS_DIR / "extra-sources.json"

DEFAULT_BATCH = 60
DEFAULT_CONCURRENCY = 4
DEFAULT_RETRIES = 4

PROVIDERS = {
    "zai": {
        "url": "https://api.z.ai/api/coding/paas/v4/chat/completions",
        "model": "glm-5.3-flash",
        "keys": ["ZAI_CODING_KEY", "ZAI_API_KEY"],
        "max_tokens": 32768,
        "extra": {"thinking": {"type": "disabled"}},
    },
    "deepseek": {
        "url": "https://api.deepseek.com/chat/completions",
        "model": "deepseek-flash",
        "keys": ["DEEPSEEK_API_KEY"],
        "max_tokens": 16384,
        "extra": {"thinking": {"type": "disabled"}},
    },
    "deepseek-chat": {
        "url": "https://api.deepseek.com/chat/completions",
        "model": "deepseek-chat",
        "keys": ["DEEPSEEK_API_KEY"],
        "max_tokens": 16384,
        "extra": {},
    },
}
PROVIDER_CHAIN = {
    "auto": ["zai", "deepseek"],
    "zai": ["zai", "deepseek"],
    "deepseek": ["deepseek", "zai"],
    "deepseek-chat": ["deepseek-chat", "deepseek"],
}

SYSTEM_PROMPT = """Ты — опытный локализатор интерфейсов. Переводишь строки веб-интерфейса PI WEB (Pi Agent) на русский язык. Исходный текст в поле "sv" может быть на шведском или английском языке; поле "es" — испанский вариант для сверки смысла, если он есть. Ключи и структуру менять нельзя.

СТИЛЬ И ТЕРМИНОЛОГИЯ
- Живой деловой русский, как в современном веб-интерфейсе; кратко и естественно, без канцелярита и кальки.
- Единые термины: session — сессия; workspace — рабочая область; project — проект; machine — машина; gateway — шлюз; plugin — плагин; package — пакет; terminal — терминал; files — файлы; settings — настройки; session daemon — сессионный демон; theme — тема; shortcuts — горячие клавиши; shortcut — горячая клавиша; chat — чат; message — сообщение; attachment — вложение; branch — ветка; worktree — рабочее дерево; tool — инструмент; tool call — вызов инструмента; provider — провайдер; model — модель; prompt — промпт / запрос; skill — навык; extension — расширение; relay — ретранслятор; archive (noun) — архив; archive (verb) — архивировать; cleanup — очистка; read-only — только для чтения; queued — в очереди; running — выполняется; failed — не удалось; upload — загрузка; download — скачивание; image — изображение; warning — предупреждение; error — ошибка; status — состояние; version — версия; update — обновление; branch (Git) — ветка; commit — коммит; diff — диф; staged — проиндексированные; untracked — неотслеживаемые; conflict — конфликт; file — файл; folder — папка; directory — каталог; path — путь; account — учётная запись; sign in — войти; log out — выйти.
- НЕ переводить: Git, MCP, PI WEB, DSH, Pi, x1o.ru, URL, ID, JSON, API, CLI, npm, HTTP, Windows, Mac, macOS, Ctrl, ⌘, Enter, Esc, Shift, Backspace, Tab, имена команд (/reload, /name), пути, код, названия моделей и провайдеров (DeepSeek, Z.ai, GLM), названия плагинов и пакетов.
- Если исходник — техническое имя или аббревиатура (Git, MCP, URL, OK, PI WEB, ID, JSON, x1o.ru, DSH, Backspace, Esc), верни без изменений.

ПЛЕЙСХОЛДЕРЫ И ТЕГИ
- Сохраняй все плейсхолдеры {...} без изменений ({name}, {detail}, {value}, {count}, {path}, {command} и т.д.); не переименовывай переменные и не меняй их количество.
- Сохраняй HTML-теги и сущности: <code>, </code>, <strong>, </strong>, <isolate>, </isolate>, <key>, </key>, <name>, </name>, <codeTag>, </codeTag>, <nameTag>, </nameTag>, &lt;, &gt;, &amp; — в том же количестве и на тех же местах.
- Сохраняй начальные/конечные пробелы, переводы строк, пунктуацию, типографику (…, ·, —, «», “”, ”), эмодзи и стрелки (↑ ↓).

ICU MessageFormat
- Синтаксис {var, plural, ...}, {var, select, ...}, селекторы (=0, one, other, yes, no, ...), фигурные скобки и # сохраняй; имена переменных и селекторы select не меняй.
- РУССКИЕ МНОЖЕСТВЕННЫЕ ФОРМЫ: если в исходнике есть plural с веткой one, добавь ветки few и many (если их нет), чтобы получился набор one/few/many/other, и сохрани все исходные ветки (=0, one, other и др.). В ветках с # используй правильную русскую форму: 1 → one («# файл»), 2–4 → few («# файла»), 5+ → many («# файлов»), прочие → other («# файла»). Для =0 сохрани исходный смысл. В select ветки few/many не добавляй.
- Если в plural нет ветки one (например, {more, plural, =0 {} other {, +# ещё}}), не добавляй few/many — сохрани исходные ветки.
- Вложенные plural/select сохраняй со всеми ветками; few/many добавляй только в plural-узлы.
- Пример: {count, plural, =0 {Файлы} one {# файл} few {# файла} many {# файлов} other {# файла}}
- Пример select: {state, select, active {Активно} failed {Ошибка} other {Неизвестно}}

ВХОД: JSON-массив объектов {"id": "<namespace>.<key>", "sv": "<шведский текст>", "es": "<испанский текст>"}.
Если для строки указаны "previous" и "problems" — это неудачный предыдущий перевод и список проблем; исправь их и верни новый перевод.
ВЫХОД: строго один JSON-объект {"<id>": "<русский текст>", ...} для ВСЕХ элементов входа. Без markdown, комментариев и пропусков."""


def load_secrets() -> dict:
    env = {}
    if SECRETS_FILE.exists():
        try:
            mode = SECRETS_FILE.stat().st_mode & 0o777
            if mode & 0o077:
                print(f"WARNING: {SECRETS_FILE} permissions are {oct(mode)}; expected 600", flush=True)
        except OSError:
            pass
        for raw in SECRETS_FILE.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            env[key.strip()] = value.strip().strip('"').strip("'")
    return env


def resolve_provider(name: str, secrets: dict) -> dict:
    cfg = dict(PROVIDERS[name])
    api_key = None
    for env_name in cfg["keys"]:
        api_key = os.environ.get(env_name) or secrets.get(env_name)
        if api_key:
            break
    if not api_key:
        raise SystemExit(f"No API key found for provider {name} (expected {', '.join(cfg['keys'])})")
    cfg["key"] = api_key
    return cfg


def extract_catalogs(path: Path) -> dict:
    code = f'import c from {json.dumps(path.resolve().as_uri())}; process.stdout.write(JSON.stringify(c));'
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", code],
        capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        raise SystemExit(f"Cannot import {path}: {proc.stderr.strip()}")
    return json.loads(proc.stdout)


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Cannot parse {path}: {exc}")


def save_json_atomic(path: Path, data) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def run_icu_check(pairs: list[dict]) -> dict:
    if not pairs:
        return {}
    proc = subprocess.run(
        ["node", str(ICU_CHECK)],
        input=json.dumps(pairs, ensure_ascii=False),
        capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"icu-check failed: {proc.stderr.strip()[:500]}")
    return json.loads(proc.stdout)


SWEDISH_LETTERS = re.compile(r"[åäöÅÄÖ]")
CYRILLIC = re.compile(r"[А-Яа-яЁё]")
# Whole Swedish words that should never survive in Russian text. These are
# reported for manual review; ICU/tag problems are hard failures.
EN_TECHNICAL_ALLOWLIST = {
    "MCP", "URL", "URLs", "JSON", "ID", "IDs", "OK", "API", "CLI", "HTTP", "HTTPS", "OAuth",
    "PI", "Pi", "PI", "WEB", "DSH", "Git", "GitHub", "npm", "Linux", "Windows", "Mac", "macOS",
    "DeepSeek", "Z.ai", "GLM", "Relays", "Material", "SDK", "UI", "PID", "HEAD", "bash",
    "Ctrl", "Esc", "Enter", "Tab", "Shift", "Backspace", "Meta", "Escape", "Home", "End", "Delete",
    "Ctrl+C", "Ctrl+D", "Ctrl+Z", "Ctrl+L", "Ctrl+R", "Ctrl+U", "Ctrl+W",
}
SWEDISH_WORDS = re.compile(
    r"\b(?:och|för|med|inte|eller|att|som|är|det|den|till|från|kan|ska|på|när|har|blir|uppdatera|inställningar|sessioner|arkiv|fil|filer)\b",
    re.IGNORECASE,
)


def basic_problems(item: dict, ru: str) -> list[str]:
    reasons: list[str] = []
    sv = item["sv"]
    if not isinstance(ru, str):
        return ["not a string"]
    if not ru.strip():
        return ["empty translation"]
    if SWEDISH_LETTERS.search(ru):
        reasons.append("untranslated Swedish letters in ru")
    if ru == sv and SWEDISH_LETTERS.search(sv):
        reasons.append("identical to Swedish source")
    if SWEDISH_LETTERS.search(sv) and not CYRILLIC.search(ru):
        reasons.append("no Cyrillic in ru although source is Swedish")
    if item.get("lang") == "en":
        # Ignore placeholder names such as {project}/{workspace} when deciding
        # whether a message still contains untranslated English words.
        source_text = re.sub(r"\{[^{}]*\}", " ", sv)
        words = re.findall(r"[A-Za-z][A-Za-z'’-]*", source_text)
        untranslated = any(word not in EN_TECHNICAL_ALLOWLIST for word in words)
        if ru == sv and untranslated:
            reasons.append("identical to English source")
        if not CYRILLIC.search(ru) and untranslated:
            reasons.append("no Cyrillic in ru although source is English")
    sv_lead = re.match(r"^\s*", sv).group(0)
    ru_lead = re.match(r"^\s*", ru).group(0)
    sv_trail = re.search(r"\s*$", sv).group(0)
    ru_trail = re.search(r"\s*$", ru).group(0)
    if sv_lead != ru_lead:
        reasons.append(f"leading whitespace changed ({sv_lead!r} -> {ru_lead!r})")
    if sv_trail != ru_trail:
        reasons.append(f"trailing whitespace changed ({sv_trail!r} -> {ru_trail!r})")
    return reasons


def validate_pairs(items: list[dict], ru_map: dict) -> tuple[dict, dict]:
    """Return (hard_errors, warnings) keyed by item id."""
    hard: dict[str, list[str]] = {}
    warnings: dict[str, list[str]] = {}
    pairs = []
    for item in items:
        ru = ru_map.get(item["id"])
        if ru is None:
            hard[item["id"]] = ["missing translation"]
            continue
        reasons = basic_problems(item, ru)
        if reasons:
            hard[item["id"]] = reasons
        else:
            if ru == item["sv"]:
                warnings.setdefault(item["id"], []).append("identical to source")
            if SWEDISH_WORDS.search(ru):
                warnings.setdefault(item["id"], []).append("possible Swedish word left")
            if not CYRILLIC.search(ru) and item["sv"] != ru:
                warnings.setdefault(item["id"], []).append("no Cyrillic (technical token?)")
            if item["sv"].count("\n") != ru.count("\n"):
                warnings.setdefault(item["id"], []).append(
                    f"line break count changed ({item['sv'].count(chr(10))} -> {ru.count(chr(10))})")
        pairs.append({"id": item["id"], "sv": item["sv"], "ru": ru})
    icu = run_icu_check(pairs)
    for item_id, result in icu.items():
        if not result.get("ok"):
            hard.setdefault(item_id, []).extend(result.get("reasons", ["ICU check failed"]))
    return hard, warnings


def api_call(provider_cfg: dict, items: list[dict], max_tokens: int) -> tuple[str, dict]:
    payload = {
        "model": provider_cfg["model"],
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": "Переведи все строки. Верни JSON-объект с теми же id:\n" + json.dumps(items, ensure_ascii=False)},
        ],
        "temperature": 0.1,
        "max_tokens": max_tokens,
        "response_format": {"type": "json_object"},
    }
    payload.update(provider_cfg["extra"])
    request = urllib.request.Request(
        provider_cfg["url"],
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": "Bearer " + provider_cfg["key"], "Content-Type": "application/json"},
    )
    last_error = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=420) as response:
                body = json.loads(response.read().decode("utf-8"))
            choice = body["choices"][0]
            content = (choice.get("message") or {}).get("content") or ""
            usage = body.get("usage") or {}
            return content, usage
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:400]
            last_error = f"HTTP {exc.code}: {detail}"
            if exc.code in (429, 500, 502, 503, 504):
                time.sleep(2 ** attempt + 1)
                continue
            raise RuntimeError(last_error)
        except Exception as exc:  # network/timeout
            last_error = f"{type(exc).__name__}: {exc}"
            time.sleep(2 ** attempt + 1)
    raise RuntimeError(f"API failed after retries: {last_error}")


def parse_json_object(content: str) -> dict:
    text = content.strip()
    if text.startswith("```"):
        body = text.split("\n", 1)[1] if "\n" in text else ""
        text = body.rsplit("```", 1)[0].strip()
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end <= start:
            raise
        parsed = json.loads(text[start:end + 1])
    if not isinstance(parsed, dict):
        raise ValueError("model response is not a JSON object")
    return parsed


def translate_batch(
    batch: list[dict],
    providers: list[str],
    secrets: dict,
    max_retries: int,
    log_prefix: str,
    usage_totals: dict,
    usage_lock: threading.Lock,
) -> tuple[dict, dict, list[dict]]:
    """Translate one batch with retries and provider fallback.

    Returns (translations, errors_by_id, unresolved_items).
    """
    by_id = {item["id"]: item for item in batch}
    pending: dict[str, dict] = {item["id"]: item for item in batch}
    previous: dict[str, str] = {}
    problems: dict[str, list[str]] = {}
    results: dict[str, str] = {}
    provider_idx = 0
    round_no = 0
    while pending:
        round_no += 1
        if round_no > max_retries + 1:
            break
        provider_name = providers[min(provider_idx, len(providers) - 1)]
        cfg = resolve_provider(provider_name, secrets)
        payload_items = []
        for item_id, item in pending.items():
            entry = {"id": item_id, "sv": item["sv"], "es": item.get("es")}
            if item_id in previous:
                entry["previous"] = previous[item_id]
                entry["problems"] = problems.get(item_id, [])
            payload_items.append(entry)
        try:
            content, usage = api_call(cfg, payload_items, cfg["max_tokens"])
        except Exception as exc:
            print(f"[{log_prefix}] round {round_no} {provider_name}: API error: {str(exc)[:240]}", flush=True)
            provider_idx = min(provider_idx + 1, len(providers) - 1)
            continue
        with usage_lock:
            for key, value in usage.items():
                if isinstance(value, (int, float)):
                    usage_totals[key] = usage_totals.get(key, 0) + value
        try:
            parsed = parse_json_object(content)
        except Exception as exc:
            print(f"[{log_prefix}] round {round_no} {provider_name}: bad JSON ({exc}); retrying", flush=True)
            problems = {item_id: [f"response was not valid JSON: {exc}"] for item_id in pending}
            continue
        got: dict[str, str] = {}
        for item_id in pending:
            value = parsed.get(item_id)
            if isinstance(value, str):
                got[item_id] = value
        # detect duplicates/extra keys silently ignored; validate got entries
        hard, _warnings = validate_pairs([pending[i] for i in got], got)
        next_pending: dict[str, dict] = {}
        for item_id, item in pending.items():
            if item_id not in got:
                next_pending[item_id] = item
                problems[item_id] = ["missing from model response"]
                continue
            if item_id in hard:
                previous[item_id] = got[item_id]
                problems[item_id] = hard[item_id]
                next_pending[item_id] = item
                continue
            results[item_id] = got[item_id]
            previous.pop(item_id, None)
            problems.pop(item_id, None)
        if next_pending:
            failed_count = len(next_pending)
            print(f"[{log_prefix}] round {round_no} {provider_name}: {len(results)} ok so far, {failed_count} need retry", flush=True)
            pending = next_pending
            if round_no >= max_retries:
                provider_idx = min(provider_idx + 1, len(providers) - 1)
            continue
        pending = {}
    return results, problems, list(pending.values())


def render_catalogs(sv: dict, extras: dict, ru: dict) -> str:
    lines = [
        "// Russian catalog for the PI WEB language-russian plugin.",
        "// 64 namespaces mirror PI WEB's language-swedish catalogs 1:1; extra",
        "// namespaces/keys were extracted from the installed PI WEB bundles by",
        "// tools/extract-extra.mjs because language-swedish does not include them.",
        "// Generated by tools/translate.py; do not edit by hand.",
        "const catalogs = {",
    ]
    namespaces = list(sv.keys()) + [ns for ns in extras if ns not in sv]
    for namespace in namespaces:
        keys = list(sv.get(namespace, {}).keys())
        for key in extras.get(namespace, {}):
            if key not in keys:
                keys.append(key)
        lines.append(f"    {json.dumps(namespace)}: {{")
        for key in keys:
            value = ru[f"{namespace}.{key}"]
            lines.append(f"        {json.dumps(key)}: {json.dumps(value, ensure_ascii=False)},")
        lines.append("    },")
    lines.extend(["};", "", "export default catalogs;", ""])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Translate PI WEB UI catalog to Russian")
    parser.add_argument("--provider", choices=sorted(PROVIDER_CHAIN), default="auto")
    parser.add_argument("--batch-size", type=int, default=DEFAULT_BATCH)
    parser.add_argument("--concurrency", type=int, default=DEFAULT_CONCURRENCY)
    parser.add_argument("--max-retries", type=int, default=DEFAULT_RETRIES)
    parser.add_argument("--namespaces", default="", help="comma-separated namespace filter")
    parser.add_argument("--ids", default="", help="comma-separated full ids (ns.key) to translate")
    parser.add_argument("--limit", type=int, default=0, help="translate at most N items (debug)")
    parser.add_argument("--force", action="store_true", help="ignore cached translations for selected items")
    parser.add_argument("--generate-only", action="store_true", help="only validate cache and write catalogs.js")
    args = parser.parse_args()

    started = time.time()
    sv = extract_catalogs(SV_CATALOGS)
    es = extract_catalogs(ES_CATALOGS)
    extras = load_json(EXTRA_SOURCES, {})
    if len(sv) != 64:
        print(f"WARNING: expected 64 Swedish namespaces, got {len(sv)}", flush=True)
    items: list[dict] = []
    for namespace, entries in sv.items():
        for key, source in entries.items():
            items.append({
                "id": f"{namespace}.{key}",
                "ns": namespace,
                "key": key,
                "sv": source,
                "es": es.get(namespace, {}).get(key),
                "lang": "sv",
            })
    for namespace, entries in extras.items():
        for key, source in entries.items():
            if namespace in sv and key in sv[namespace]:
                continue
            items.append({
                "id": f"{namespace}.{key}",
                "ns": namespace,
                "key": key,
                "sv": source,
                "es": es.get(namespace, {}).get(key),
                "lang": "en",
            })

    selected = items
    if args.namespaces:
        allowed = {part.strip() for part in args.namespaces.split(",") if part.strip()}
        selected = [item for item in selected if item["ns"] in allowed]
    if args.ids:
        allowed = {part.strip() for part in args.ids.split(",") if part.strip()}
        selected = [item for item in selected if item["id"] in allowed]
    if args.limit:
        selected = selected[:args.limit]

    cache: dict[str, str] = load_json(CACHE_FILE, {})
    selected_ids = {item["id"] for item in selected}
    if args.force:
        for item_id in selected_ids:
            cache.pop(item_id, None)

    # Drop invalid cached entries so they are retranslated.
    cached_items = [item for item in selected if item["id"] in cache]
    if cached_items:
        cached_map = {item["id"]: cache[item["id"]] for item in cached_items}
        hard, _ = validate_pairs(cached_items, cached_map)
        for item_id in hard:
            print(f"[cache] dropping invalid cached translation: {item_id}: {'; '.join(hard[item_id])[:200]}", flush=True)
            cache.pop(item_id, None)

    todo = [item for item in selected if item["id"] not in cache]
    print(f"selected {len(selected)} items; cached {len(selected) - len(todo)}; to translate {len(todo)}", flush=True)

    usage_totals: dict[str, int] = {}
    usage_lock = threading.Lock()
    failures: list[dict] = []

    if todo and not args.generate_only:
        secrets = load_secrets()
        providers = PROVIDER_CHAIN[args.provider]
        # Keep namespaces together where possible; chunks are contiguous in catalog order.
        batches = [todo[i:i + args.batch_size] for i in range(0, len(todo), args.batch_size)]
        print(f"translating {len(todo)} items in {len(batches)} batches with {args.concurrency} workers (provider chain: {', '.join(providers)})", flush=True)
        save_lock = threading.Lock()
        completed = 0
        with ThreadPoolExecutor(max_workers=max(1, args.concurrency)) as executor:
            future_map = {}
            for index, batch in enumerate(batches):
                prefix = f"b{index + 1:02d}/{len(batches):02d}"
                future_map[executor.submit(
                    translate_batch, batch, providers, secrets, args.max_retries, prefix, usage_totals, usage_lock
                )] = (index, batch)
            for future in as_completed(future_map):
                index, batch = future_map[future]
                try:
                    results, problems, unresolved = future.result()
                except Exception as exc:
                    print(f"[b{index + 1:02d}] batch crashed: {exc}", flush=True)
                    failures.extend({"id": item["id"], "reasons": [f"batch crashed: {exc}"]} for item in batch)
                    continue
                with save_lock:
                    cache.update(results)
                    save_json_atomic(CACHE_FILE, cache)
                completed += 1
                print(f"[b{index + 1:02d}/{len(batches):02d}] done: +{len(results)} translated, {len(unresolved)} unresolved ({completed}/{len(batches)} batches)", flush=True)
                for item in unresolved:
                    failures.append({"id": item["id"], "reasons": problems.get(item["id"], ["unresolved after retries"])})

    # Full validation of everything selected.
    selected_map = {item["id"]: cache[item["id"]] for item in selected if item["id"] in cache}
    hard, warnings = validate_pairs(selected, selected_map)
    missing = [item["id"] for item in selected if item["id"] not in cache]
    if missing:
        for item_id in missing:
            hard.setdefault(item_id, []).append("not translated")

    # Generate catalog only when every selected item is valid; otherwise still
    # report precisely what is missing so the next `--ids` run can finish.
    generated = False
    if not hard:
        # Build full map for all 1836 keys (if filter was used, require full cache).
        full_map = {item["id"]: cache[item["id"]] for item in items if item["id"] in cache}
        all_hard, all_warnings = validate_pairs(items, full_map)
        if not all_hard:
            CATALOGS_OUT.write_text(render_catalogs(sv, extras, full_map), encoding="utf-8")
            generated = True
            cache = full_map
            save_json_atomic(CACHE_FILE, cache)
            print(f"wrote {CATALOGS_OUT} ({len(full_map)} entries, {len(sv) + len([ns for ns in extras if ns not in sv])} namespaces)", flush=True)
        else:
            print(f"not generating catalog: {len(all_hard)} entries outside the selection are missing/invalid", flush=True)

    identical = sorted(item_id for item_id, value in selected_map.items()
                       if any(i["id"] == item_id and i["sv"] == value for i in selected))
    latin_only = sorted(item_id for item_id, value in selected_map.items() if not CYRILLIC.search(value))

    report = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "provider_chain": PROVIDER_CHAIN[args.provider],
        "elapsed_seconds": round(time.time() - started, 1),
        "source_namespaces": len(sv),
        "source_keys": len(items),
        "swedish_namespaces": len(sv),
        "swedish_keys": sum(len(v) for v in sv.values()),
        "extra_namespaces": len([ns for ns in extras if ns not in sv]),
        "extra_keys": sum(len(v) for v in extras.values()),
        "selected_keys": len(selected),
        "cached_keys": len(cache),
        "translated_this_run": len(todo) if not args.generate_only else 0,
        "generated_catalog": generated,
        "hard_errors": hard,
        "warnings": warnings,
        "identical_to_source": identical,
        "latin_only": latin_only,
        "usage": usage_totals,
        "failed_items": failures,
    }
    if hard or failures:
        save_json_atomic(FAILED_FILE, {"hard_errors": hard, "failed_items": failures})
        save_json_atomic(REPORT_FILE, report)
        print(f"FAILED: {len(hard)} hard errors, {len(failures)} failed items; see {FAILED_FILE}", flush=True)
        for item_id, reasons in list(hard.items())[:25]:
            print(f"  {item_id}: {'; '.join(reasons)[:250]}", flush=True)
        return 1
    save_json_atomic(REPORT_FILE, report)
    if FAILED_FILE.exists():
        FAILED_FILE.unlink()
    print(f"OK: {len(selected_map)} selected entries valid; identical-to-source: {len(identical)}; latin-only: {len(latin_only)}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
