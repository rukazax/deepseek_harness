#!/usr/bin/env python3
"""Русификация формы «private-input» PI WEB (пакет @jmfederico/pi-web-private-input).

Пакет не использует registerMessages/localization: строки формы зашиты в
dist/pi-packages/private-input/browser/pi-web-plugin.js. Скрипт идемпотентно
заменяет английские UI-строки на русские, сохраняя бэкап оригинала.

Зачем: «полностью русифицировать Pi» (16.12.2026). После обновления PI WEB
запустить повторно: `python3 tools/patch-private-input.py` (если пакет
обновился и строки изменились — скрипт сообщит, какие не найдены).

Использование:
  python3 patch-private-input.py            # применить (с бэкапом)
  python3 patch-private-input.py --check    # только проверить
  python3 patch-private-input.py --revert   # вернуть бэкап
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import shutil
import sys
from pathlib import Path

TARGET = Path("/usr/lib/node_modules/@jmfederico/pi-web/dist/pi-packages/private-input/browser/pi-web-plugin.js")
BACKUP_DIR = Path("/opt/pi-agent/plugins/language-russian/tools/backups")
BACKUP = BACKUP_DIR / "pi-web-plugin.private-input.orig.js"

# Точные английские строки из private-input/browser/pi-web-plugin.js (1.202612.4) -> русские.
REPL: list[tuple[str, str]] = [
    ("This secret contains line breaks. Remove them before switching to a single line.",
     "Секрет содержит переносы строк. Удалите их перед переключением на однострочный ввод."),
    ("This secret is too large. Enter no more than 64 KiB of UTF-8 text.",
     "Секрет слишком большой. Введите не более 64 КиБ текста UTF-8."),
    ("Different session", "Другая сессия"),
    ("This private input request is not available in this conversation.",
     "Этот запрос приватного ввода недоступен в данной беседе."),
    ("Backend unavailable", "Бэкенд недоступен"),
    ("Unexpected response", "Неожиданный ответ"),
    ("The agent is busy or this request is no longer active. Check status when the conversation is idle.",
     "Агент занят или запрос больше не активен. Проверьте статус, когда беседа освободится."),
    ("Agent notification wasn’t confirmed. Choose Notify agent to retry when the conversation is idle.",
     "Уведомление агенту не подтверждено. Нажмите «Уведомить агента», чтобы повторить, когда беседа освободится."),
    ("Couldn’t confirm the result. Check status before trying again. Your secret won’t be resent.",
     "Не удалось подтвердить результат. Проверьте статус перед повтором. Секрет повторно не отправляется."),
    ("File saved.", "Файл сохранён."),
    ("Request cancelled. No file was written.", "Запрос отменён. Файл не записан."),
    ("Saving the file. Check status to see if it’s finished.",
     "Файл сохраняется. Проверьте статус, чтобы узнать, завершено ли сохранение."),
    ("Saving was interrupted. Choose Report interruption to inform the agent without sending your secret again.",
     "Сохранение прервано. Нажмите «Сообщить о прерывании», чтобы уведомить агента без повторной отправки секрета."),
    ("The destination already exists. It was not overwritten.",
     "Назначение уже существует. Файл не перезаписан."),
    ("The destination changed after confirmation. No file was written.",
     "Назначение изменилось после подтверждения. Файл не записан."),
    ("Saving couldn’t be confirmed. The file may exist. Don’t submit the secret again.",
     "Не удалось подтвердить сохранение. Файл мог быть создан. Не отправляйте секрет повторно."),
    ("The file could not be written. Ask the agent for a new request if needed.",
     "Файл не удалось записать. При необходимости попросите агента создать новый запрос."),
    ('aria-label="Save a secret"', 'aria-label="Сохранить секрет"'),
    ("Save to: ", "Сохранить в: "),
    ("Multiline text is visible while editing in this browser. Choose Show to continue.",
     "Многострочный текст виден при редактировании в этом браузере. Нажмите «Показать», чтобы продолжить."),
    ('aria-label=${this.revealed ? "Hide secret" : "Show secret"}',
     'aria-label=${this.revealed ? "Скрыть секрет" : "Показать секрет"}'),
    ('${this.revealed ? "Hide" : "Show"}', '${this.revealed ? "Скрыть" : "Показать"}'),
    ('${this.multiline ? "Use single line" : "Use multiline"}',
     '${this.multiline ? "Однострочный ввод" : "Многострочный ввод"}'),
    ('${e.status === "writing" ? "Report interruption" : "Notify agent"}',
     '${e.status === "writing" ? "Сообщить о прерывании" : "Уведомить агента"}'),
    ('>Save file</button>', '>Сохранить файл</button>'),
    ('>Cancel</button>', '>Отмена</button>'),
    ('>Check status</button>', '>Проверить статус</button>'),
    ('<label for="secret-multiline">Secret</label>', '<label for="secret-multiline">Секрет</label>'),
    ('<label for="secret-single-line">Secret</label>', '<label for="secret-single-line">Секрет</label>'),
    ('name: "Private input"', 'name: "Приватный ввод"'),
]


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:16]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--revert", action="store_true")
    args = ap.parse_args()
    if not TARGET.exists():
        print(f"НЕТ ЦЕЛИ: {TARGET}", file=sys.stderr)
        return 2
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    if args.revert:
        if not BACKUP.exists():
            print(f"Нет бэкапа: {BACKUP}", file=sys.stderr)
            return 2
        shutil.copy2(BACKUP, TARGET)
        print(f"восстановлен оригинал из {BACKUP}; sha={sha(TARGET)}")
        return 0
    s = TARGET.read_text(encoding="utf-8")
    already = [ru for en, ru in REPL if ru in s]
    remaining = [(en, ru) for en, ru in REPL if en in s and ru not in s]
    if args.check:
        print(f"target sha={sha(TARGET)}; уже переведено {len(already)}/{len(REPL)}; осталось заменить {len(remaining)}")
        for en, _ in remaining[:10]:
            print("  missing:", en[:90])
        return 0 if not remaining else 1
    if not remaining:
        print(f"уже применено ({len(already)}/{len(REPL)}); sha={sha(TARGET)}")
        return 0
    if not BACKUP.exists():
        shutil.copy2(TARGET, BACKUP)
        print(f"бэкап оригинала: {BACKUP} (sha={sha(BACKUP)}, {dt.datetime.now().isoformat(timespec='seconds')})")
    out = s
    applied = 0
    for en, ru in remaining:
        if en in out:
            out = out.replace(en, ru)
            applied += 1
    missing = [(en, ru) for en, ru in REPL if en in out and ru not in out]
    TARGET.write_text(out, encoding="utf-8")
    print(f"заменено {applied} строк; осталось не найдено {len(missing)}; sha={sha(TARGET)}")
    for en, _ in missing[:10]:
        print("  WARN missing:", en[:100])
    return 0 if not missing else 1


if __name__ == "__main__":
    sys.exit(main())
