"""Mailbox profiles: one directory = one mailbox interface for one chat."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from .config import Mailbox, Paths, _slugify
from .util import ensure_dir, now_utc

MAILBOX_YAML = """\
# Профиль почтового ящика. Один профиль = один чат-интерфейс.
slug: {slug}
title: {title}
account: {account}
purpose: {purpose}
folders:
{folders}
# Правила обработки. Действуют только при явном `mailctl process --yes`.
rules: []
options:
  default_limit: 20
  # Показывать только письма, прошедшие фильтр (например, от определённых адресов)
  filter: {{}}
"""

AGENTS_MD = """\
# Почтовый ящик «{title}»

Этот каталог — интерфейс одного почтового ящика. Чат, открытый здесь, работает
**только** с ящиком `{slug}` (аккаунт `{account}`).

## Главное правило

Все действия с почтой — только через CLI и только с `--mailbox {slug}`:

```bash
mailctl mailbox show {slug}
mailctl check --mailbox {slug}
mailctl list --mailbox {slug} --limit 20
mailctl read --mailbox {slug} <uid>
```

Не читай и не изменяй другие ящики: это задача управляющего чата в корне
рабочего пространства.

## Что делать при старте

1. `mailctl mailbox show {slug}` — проверь состояние и папки.
2. `mailctl check --mailbox {slug}` — что пришло с прошлой проверки.
3. Коротко отчитайся владельцу: сколько новых писем, от кого, что требует
   внимания. Не пересказывай всю переписку.

## Обработка

- Письма не удалять и не отправлять ответы без прямого указания владельца.
- Перемещение/пометки — только по правилам профиля или по просьбе.
- Вложения сохранять в `out/` этого каталога, не в чужие папки.
- Ссылки на скачивание из писем (Яндекс.Диск и аналоги) — часть исходных
  материалов: собирать и отрабатывать, если это относится к делу ящика.

## Полезные команды

| Задача | Команда |
|---|---|
| Проверить новую почту | `mailctl check --mailbox {slug}` |
| Список последних | `mailctl list --mailbox {slug} --limit 20` |
| Только непрочитанные | `mailctl list --mailbox {slug} --unread` |
| Поиск | `mailctl search --mailbox {slug} "счёт" --since 30d` |
| Прочитать письмо | `mailctl read --mailbox {slug} <uid>` |
| Вложения | `mailctl attachments --mailbox {slug} <uid> --dir out` |
| Пометить прочитанным | `mailctl mark --mailbox {slug} <uid> --seen` |
| Переместить | `mailctl move --mailbox {slug} <uid> --to Archive` |
| Правила (dry-run) | `mailctl process --mailbox {slug}` |
| Правила (применить) | `mailctl process --mailbox {slug} --yes` |

Полный справочник: `mailctl --help` и `README.md` в корне рабочего пространства.
"""

PROMPT_MD = """\
Ты — почтовый интерфейс ящика «{title}» (`{email}`).

Рабочий каталог: `{path}`.
Профиль ящика: `{slug}` (аккаунт `{account}`).
Назначение: {purpose}

Правила:
1. Работай только с этим ящиком. Любая команда — с `--mailbox {slug}`.
2. Начни с `mailctl mailbox show {slug}` и `mailctl check --mailbox {slug}`.
3. Не удаляй письма, не отправляй ответы и не меняй папки без прямого указания.
4. Отвечай владельцу коротко: новые письма, важное, что требует решения.
5. Вложения складывай в `{path}/out/`.
6. Полный интерфейс: `mailctl --help`, `README.md` в корне workspace.
"""


def _yaml_list(values: list[str]) -> str:
    return "\n".join(f"  - {json.dumps(value, ensure_ascii=False)}" for value in values) or "  - INBOX"


def create_mailbox(
    paths: Paths,
    *,
    slug: str,
    account: str,
    account_email: str = "",
    title: str = "",
    folders: list[str] | None = None,
    purpose: str = "",
    overwrite: bool = False,
) -> Path:
    slug = _slugify(slug)
    path = paths.mailboxes_dir / slug
    if path.exists() and (path / "mailbox.yaml").exists() and not overwrite:
        raise FileExistsError(f"mailbox profile already exists: {path}")
    ensure_dir(path, 0o755)
    ensure_dir(path / "out", 0o700)
    ensure_dir(path / "state", 0o700)
    folders = folders or ["INBOX"]
    title = title or slug
    data = MAILBOX_YAML.format(
        slug=slug,
        title=json.dumps(title, ensure_ascii=False),
        account=account,
        purpose=json.dumps(purpose or "—", ensure_ascii=False),
        folders=_yaml_list(folders),
    )
    (path / "mailbox.yaml").write_text(data, encoding="utf-8")
    (path / "AGENTS.md").write_text(
        AGENTS_MD.format(slug=slug, title=title, account=account), encoding="utf-8"
    )
    (path / "PROMPT.md").write_text(
        PROMPT_MD.format(
            slug=slug, title=title, account=account, email=account_email or account,
            path=path, purpose=purpose or "—",
        ),
        encoding="utf-8",
    )
    (path / "README.md").write_text(
        f"# {title}\n\nПрофиль ящика `{slug}`. Интерфейс — `mailctl --mailbox {slug}`.\n",
        encoding="utf-8",
    )
    return path


def mailbox_prompt(mailbox: Mailbox, paths: Paths, account_email: str = "") -> str:
    path = mailbox.path or (paths.mailboxes_dir / mailbox.slug)
    return PROMPT_MD.format(
        slug=mailbox.slug,
        title=mailbox.title,
        account=mailbox.account,
        email=account_email or mailbox.account,
        path=path,
        purpose=mailbox.purpose or "—",
    )


def find_mailbox_for_path(paths: Paths, cwd: Path) -> str | None:
    """If the current directory is inside a mailbox profile, return its slug."""
    try:
        resolved = cwd.resolve()
        root = paths.mailboxes_dir.resolve()
        relative = resolved.relative_to(root)
    except ValueError:
        return None
    if not relative.parts:
        return None
    candidate = root / relative.parts[0]
    if (candidate / "mailbox.yaml").exists():
        return candidate.name
    return None


def mailbox_status(mailbox: Mailbox, paths: Paths) -> dict[str, Any]:
    path = mailbox.path or (paths.mailboxes_dir / mailbox.slug)
    out = path / "out"
    files = sorted(out.glob("*")) if out.exists() else []
    return {
        "slug": mailbox.slug,
        "title": mailbox.title,
        "account": mailbox.account,
        "purpose": mailbox.purpose,
        "folders": mailbox.folders,
        "rules": len(mailbox.rules),
        "path": str(path),
        "out_files": len(files),
        "last_activity": max((f.stat().st_mtime for f in files), default=None),
        "now": now_utc().isoformat(),
    }


def add_rule(path: Path, rule: dict[str, Any]) -> None:
    data = yaml.safe_load((path / "mailbox.yaml").read_text(encoding="utf-8")) or {}
    rules = list(data.get("rules") or [])
    rules.append(rule)
    data["rules"] = rules
    (path / "mailbox.yaml").write_text(
        yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=120),
        encoding="utf-8",
    )
