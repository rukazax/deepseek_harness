"""Command line interface for the workspace IMAP client."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

import yaml

from . import __version__
from .config import (
    Account,
    ConfigError,
    Mailbox,
    Paths,
    _slugify,
    get_mailbox,
    guess_provider,
    list_mailboxes,
    load_registry,
    provider_preset,
)
from .imap import (
    AuthError,
    ImapClient,
    ImapError,
    NetworkError,
    NotFoundError,
    _quote_bytes,
    decode_mailbox,
    encode_mailbox,
)
from .parse import parse_message
from .profiles import (
    create_mailbox,
    find_mailbox_for_path,
    mailbox_prompt,
    mailbox_status,
)
from .secrets import SecretError, describe_secret, get_password, in_keepass, kdbx_available
from .smtp import SmtpError, build_reply, compose, send
from .store import Store
from .util import (
    ensure_dir,
    format_size,
    human_date,
    imap_date,
    iso,
    now_msk,
    now_utc,
    parse_since,
    safe_filename,
    truncate,
    unique_path,
)

USE_COLOR = sys.stdout.isatty()
EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2
EXIT_AUTH = 3
EXIT_NETWORK = 4
EXIT_NOT_FOUND = 5


# --------------------------------------------------------------------------
# output helpers
# --------------------------------------------------------------------------

def color(text: str, code: str) -> str:
    return f"\033[{code}m{text}\033[0m" if USE_COLOR else text


def bold(text: str) -> str:
    return color(text, "1")


def dim(text: str) -> str:
    return color(text, "2")


def red(text: str) -> str:
    return color(text, "31")


def green(text: str) -> str:
    return color(text, "32")


def yellow(text: str) -> str:
    return color(text, "33")


def jsonable(value: Any) -> Any:
    if isinstance(value, datetime):
        return iso(value)
    if isinstance(value, bytes):
        return f"<{len(value)} bytes>"
    if isinstance(value, dict):
        return {key: jsonable(item) for key, item in value.items() if key != "_attachment_data"}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    return value


def emit_json(value: Any) -> None:
    print(json.dumps(jsonable(value), ensure_ascii=False, indent=2, default=str))


def render_table(headers: list[str], rows: list[list[str]], max_widths: list[int] | None = None) -> str:
    if not rows:
        return dim("(пусто)")
    widths = [len(header) for header in headers]
    for row in rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))
    if max_widths:
        widths = [min(width, limit) for width, limit in zip(widths, max_widths)]
    lines = []
    header_line = "  ".join(header.ljust(widths[index]) for index, header in enumerate(headers))
    lines.append(bold(header_line))
    lines.append(dim("  ".join("─" * width for width in widths)))
    for row in rows:
        cells = []
        for index, cell in enumerate(row):
            cell = cell.replace("\n", " ")
            if len(cell) > widths[index]:
                cell = cell[: max(0, widths[index] - 1)] + "…"
            cells.append(cell.ljust(widths[index]))
        lines.append("  ".join(cells))
    return "\n".join(lines)


def account_row(account: Account) -> list[str]:
    return [
        account.slug,
        account.email,
        account.host or "—",
        "on" if account.enabled else "off",
        describe_secret(account),
    ]


def message_row(message: dict[str, Any], folder: str = "") -> list[str]:
    sender = message.get("from") or {}
    who = sender.get("name") or sender.get("email") or "—"
    flags = []
    if message.get("unread"):
        flags.append("●")
    if message.get("flagged"):
        flags.append("★")
    if message.get("has_attachments"):
        flags.append("📎")
    return [
        str(message.get("uid") or ""),
        human_date(message.get("date")),
        truncate(who, 24),
        truncate(message.get("subject") or "(без темы)", 62),
        "".join(flags),
    ]


def print_messages(messages: list[dict[str, Any]], folder: str = "") -> None:
    rows = [message_row(message, folder) for message in messages]
    print(render_table(["UID", "Дата", "От", "Тема", ""], rows, max_widths=[8, 16, 24, 62, 4]))
    print(dim(f"всего: {len(messages)}"))


# --------------------------------------------------------------------------
# scope resolution
# --------------------------------------------------------------------------

class Scope:
    def __init__(
        self,
        paths: Paths,
        registry,
        account: Account | None,
        mailbox: Mailbox | None,
        folders: list[str],
    ):
        self.paths = paths
        self.registry = registry
        self.account = account
        self.mailbox = mailbox
        self.folders = folders or ["INBOX"]

    @property
    def account_slug(self) -> str:
        return self.account.slug if self.account else ""

    @property
    def folder(self) -> str:
        return self.folders[0]


def resolve_scope(args, paths: Paths, registry, *, require_account: bool = True, all_folders: bool = False) -> Scope:
    mailbox = None
    mailbox_slug = getattr(args, "mailbox", None)
    if not mailbox_slug:
        detected = find_mailbox_for_path(paths, Path.cwd())
        if detected:
            mailbox_slug = detected
    if mailbox_slug:
        mailbox = get_mailbox(paths, mailbox_slug)
        account = registry.get(mailbox.account)
        folders = list(mailbox.folders) if not all_folders else list(mailbox.folders)
        return Scope(paths, registry, account, mailbox, folders)

    account_key = getattr(args, "account", None)
    if not account_key:
        if require_account:
            raise ConfigError(
                "укажите --account <slug|email> или --mailbox <slug> (список: mailctl accounts list)"
            )
        return Scope(paths, registry, None, None, ["INBOX"])
    account = registry.get(account_key)
    folders = [getattr(args, "folder", None) or "INBOX"]
    return Scope(paths, registry, account, None, folders)


def open_store(paths: Paths) -> Store:
    return Store(paths.db_path)


# --------------------------------------------------------------------------
# accounts
# --------------------------------------------------------------------------

def cmd_accounts_list(args, paths: Paths) -> int:
    registry = load_registry(paths)
    accounts = list(registry.accounts.values())
    if not accounts:
        print(dim("Аккаунтов пока нет. Добавьте: mailctl accounts add --email you@example.com"))
        return EXIT_OK
    rows = [account_row(account) for account in accounts]
    if args.json:
        emit_json({"accounts": [account.to_dict() for account in accounts]})
    else:
        print(render_table(["slug", "email", "IMAP", "вкл", "секрет"], rows, max_widths=[26, 34, 24, 4, 46]))
    return EXIT_OK


def cmd_accounts_show(args, paths: Paths) -> int:
    registry = load_registry(paths)
    account = registry.get(args.account)
    data = account.to_dict()
    data["secret_status"] = describe_secret(account)
    if args.json:
        emit_json(data)
        return EXIT_OK
    print(bold(account.label))
    for key in ("slug", "email", "provider", "username", "imap", "smtp", "folders", "enabled", "notes"):
        print(f"{key:10} {data.get(key)}")
    print(f"{'secret':10} {describe_secret(account)}")
    return EXIT_OK


def cmd_accounts_add(args, paths: Paths) -> int:
    registry = load_registry(paths)
    email = args.email.strip()
    if "@" not in email:
        raise ConfigError(f"not an email address: {email}")
    slug = _slugify(args.slug or email)
    if slug in registry.accounts:
        raise ConfigError(f"account already exists: {slug}")
    provider = args.provider or guess_provider(email)
    preset = provider_preset(provider)
    imap = dict(preset.get("imap") or {})
    smtp = dict(preset.get("smtp") or {})
    if args.imap_host:
        imap["host"] = args.imap_host
    if args.imap_port:
        imap["port"] = args.imap_port
    if args.smtp_host:
        smtp["host"] = args.smtp_host
    if args.smtp_port:
        smtp["port"] = args.smtp_port
    if not imap.get("host"):
        raise ConfigError("unknown provider; pass --imap-host and --smtp-host")
    account = Account(
        slug=slug,
        email=email,
        label=args.label or email,
        provider=provider,
        username=args.username or email,
        imap=imap,
        smtp=smtp,
        secret={"backend": "kdbx", "entry": args.secret_entry or f"IMAP — {email}"},
        enabled=not args.disabled,
        notes=args.notes or "",
        created_at=now_utc().isoformat(),
    )
    registry.accounts[slug] = account
    registry.save()
    print(f"{green('added')} {slug} <{email}> provider={provider}")
    if args.no_test:
        return EXIT_OK
    return test_account(account, paths, as_json=args.json)


def test_account(
    account: Account,
    paths: Paths,
    *,
    as_json: bool = False,
    timeout: int = 45,
    silent: bool = False,
) -> int:
    result: dict[str, Any] = {"account": account.slug, "email": account.email, "ok": False}
    try:
        with ImapClient(account, timeout=timeout) as client:
            folders = client.list_folders()
            status = client.status("INBOX")
            result.update(
                {
                    "ok": True,
                    "host": account.host,
                    "folders": len(folders),
                    "folder_names": [folder.name for folder in folders],
                    "inbox": status,
                    "capabilities": client.capabilities()[:20],
                }
            )
    except (AuthError, SecretError) as exc:
        result["error"] = str(exc)
        result["kind"] = "auth"
    except (ImapError, NetworkError) as exc:
        result["error"] = str(exc)
        result["kind"] = "network"
    except Exception as exc:  # noqa: BLE001 - a doctor must not crash
        result["error"] = f"{type(exc).__name__}: {exc}"
        result["kind"] = "other"
    if silent:
        pass
    elif as_json:
        emit_json(result)
    elif result["ok"]:
        inbox = result["inbox"]
        print(
            f"{green('ok')} {account.slug} <{account.email}>  folders={result['folders']}  "
            f"INBOX: {inbox.get('messages')} msgs, {inbox.get('unseen')} unseen"
        )
    else:
        print(f"{red('fail')} {account.slug} <{account.email}>: {result['error']}")
    return EXIT_OK if result["ok"] else (EXIT_AUTH if result.get("kind") == "auth" else EXIT_ERROR)


def cmd_accounts_test(args, paths: Paths) -> int:
    registry = load_registry(paths)
    if args.all:
        accounts = registry.enabled()
        if not accounts:
            print(dim("нет включённых аккаунтов"))
            return EXIT_OK
        results = [test_account(account, paths, as_json=False, timeout=args.timeout) for account in accounts]
        return EXIT_OK if all(code == EXIT_OK for code in results) else EXIT_ERROR
    account = registry.get(args.account)
    return test_account(account, paths, as_json=args.json, timeout=args.timeout)


def cmd_accounts_remove(args, paths: Paths) -> int:
    registry = load_registry(paths)
    account = registry.get(args.account)
    if not args.yes:
        print(f"Будет удалён только профиль аккаунта {account.slug}; письма и секрет останутся.")
        print("Повторите с --yes")
        return EXIT_OK
    del registry.accounts[account.slug]
    registry.save()
    print(f"{green('removed')} {account.slug}")
    return EXIT_OK


def cmd_accounts_set_secret(args, paths: Paths) -> int:
    registry = load_registry(paths)
    account = registry.get(args.account)
    if args.password_stdin:
        password = sys.stdin.readline().rstrip("\r\n")
    else:
        import getpass

        password = getpass.getpass(f"Пароль приложения для {account.email}: ")
    if not password:
        raise ConfigError("пустой пароль")
    entry = args.entry or (account.secret or {}).get("entry") or f"IMAP — {account.email}"
    helper = Path(__file__).resolve().parent.parent / "tools" / "kdbx_put.py"
    payload = json.dumps(
        {
            "title": entry,
            "username": account.username,
            "password": password,
            "url": account.host,
            "group": "Почта",
            "notes": f"IMAP/SMTP application password for {account.email}",
        },
        ensure_ascii=False,
    )
    python = "/opt/kdbx-venv/bin/python" if Path("/opt/kdbx-venv/bin/python").exists() else sys.executable
    process = subprocess.run(
        [python, str(helper)],
        input=payload,
        text=True,
        capture_output=True,
        timeout=60,
    )
    if process.returncode != 0:
        raise ConfigError(f"cannot write KeePass entry: {process.stderr.strip() or process.stdout.strip()}")
    account.secret = {"backend": "kdbx", "entry": entry}
    registry.save()
    print(f"{green('saved')} application password for {account.slug} -> KeePass entry {entry!r}")
    print("Проверка: mailctl accounts test " + account.slug)
    return EXIT_OK


def cmd_accounts_discover(args, paths: Paths) -> int:
    registry = load_registry(paths)
    if not kdbx_available():
        raise ConfigError("kdbx CLI не найден")
    process = subprocess.run(["kdbx", "ls", args.group], capture_output=True, text=True, timeout=30)
    if process.returncode != 0:
        raise ConfigError(process.stderr.strip() or "kdbx ls failed")
    emails: dict[str, str] = {}
    for line in process.stdout.splitlines():
        parts = [part.strip() for part in line.split("|")]
        if len(parts) < 2:
            continue
        username = parts[1]
        if "@" in username and "." in username.rsplit("@", 1)[-1]:
            emails.setdefault(username.lower(), parts[0])
    rows = []
    for email, title in sorted(emails.items()):
        slug = _slugify(email)
        configured = any(a.email.lower() == email for a in registry.accounts.values())
        rows.append([email, guess_provider(email), "да" if configured else "—", title])
    if args.json:
        emit_json({"candidates": [{"email": r[0], "provider": r[1], "configured": r[2] == "да", "entry": r[3]} for r in rows]})
    else:
        print(render_table(["email", "provider", "в профиле", "запись KeePass"], rows, max_widths=[36, 10, 10, 36]))
    return EXIT_OK


# --------------------------------------------------------------------------
# folders
# --------------------------------------------------------------------------

def cmd_folders(args, paths: Paths) -> int:
    scope = resolve_scope(args, paths, load_registry(paths))
    assert scope.account
    with ImapClient(scope.account, timeout=args.timeout) as client:
        folders = client.list_folders(refresh=True)
        rows = []
        mapping: dict[str, str] = {}
        import time as _time

        for index, folder in enumerate(folders):
            if folder.role and folder.role not in mapping:
                mapping[folder.role] = folder.name
            counts = {}
            if args.counts:
                if index:
                    _time.sleep(0.25)
                try:
                    counts = client.status(folder.name)
                except ImapError:
                    counts = {}
            rows.append(
                [
                    folder.name,
                    folder.role or "—",
                    str(counts.get("messages", "—")) if args.counts else "—",
                    str(counts.get("unseen", "—")) if args.counts else "—",
                ]
            )
        if args.save_map and mapping:
            scope.account.folders.update(mapping)
            registry = load_registry(paths)
            registry.accounts[scope.account.slug].folders = scope.account.folders
            registry.save()
    if args.json:
        emit_json({"account": scope.account.slug, "folders": [{"name": r[0], "role": r[1], "messages": r[2], "unseen": r[3]} for r in rows], "map": mapping})
    else:
        print(render_table(["папка", "роль", "писем", "новых"], rows, max_widths=[40, 10, 8, 8]))
    return EXIT_OK


# --------------------------------------------------------------------------
# list / search
# --------------------------------------------------------------------------

def _search_criteria(args, since: datetime | None) -> list[Any]:
    criteria: list[Any] = []
    if getattr(args, "unread", False):
        criteria.append("UNSEEN")
    if getattr(args, "flagged", False):
        criteria.append("FLAGGED")
    if since:
        criteria.extend(["SINCE", imap_date(since)])
    if getattr(args, "before", None):
        criteria.extend(["BEFORE", imap_date(parse_since(args.before))])
    if getattr(args, "from_filter", None):
        criteria.extend([b"FROM", _quote_bytes(args.from_filter)])
    if getattr(args, "subject_filter", None):
        criteria.extend([b"SUBJECT", _quote_bytes(args.subject_filter)])
    if getattr(args, "query", None):
        criteria.extend([b"TEXT", _quote_bytes(args.query)])
    return criteria


def _fetch_list(scope: Scope, args) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    assert scope.account
    folder = args.folder or scope.folder
    since = parse_since(args.since) if getattr(args, "since", None) else None
    criteria = _search_criteria(args, since) or ["ALL"]
    with ImapClient(scope.account, timeout=args.timeout) as client:
        client.select(folder, readonly=True)
        try:
            uids = client.search(criteria, charset="UTF-8" if any(isinstance(c, bytes) for c in criteria) else None)
        except ImapError:
            uids = client.search(criteria)
        uids = list(reversed(uids))
        start = max(0, int(args.offset or 0))
        fetch_limit = int(args.limit) * 5 if getattr(args, "has_attachment", False) else int(args.limit)
        selected = uids[start : start + fetch_limit]
        messages = client.fetch_headers(selected)
        if getattr(args, "has_attachment", False):
            messages = [message for message in messages if message.get("has_attachments")][: int(args.limit)]
        messages.sort(key=lambda item: item.get("date") or item.get("internal_date") or datetime.min.replace(tzinfo=now_utc().tzinfo), reverse=True)
    meta = {
        "account": scope.account.slug,
        "folder": folder,
        "total_matching": len(uids),
        "offset": start,
        "limit": args.limit,
        "returned": len(messages),
    }
    return messages, meta


def cmd_list(args, paths: Paths) -> int:
    scope = resolve_scope(args, paths, load_registry(paths))
    messages, meta = _fetch_list(scope, args)
    if not args.no_cache:
        with open_store(paths) as store:
            store.upsert_messages(scope.account_slug, meta["folder"], messages)
    if args.json:
        emit_json({"meta": meta, "messages": messages})
    else:
        print(bold(f"{scope.account.email} / {meta['folder']}") + dim(f"  {meta['total_matching']} совпадений"))
        print_messages(messages, meta["folder"])
    return EXIT_OK


def cmd_search(args, paths: Paths) -> int:
    if not args.query and not any([args.from_filter, args.subject_filter, args.unread, args.since]):
        raise ConfigError("нужен запрос или хотя бы один фильтр (--query/--from/--subject/--since/--unread)")
    return cmd_list(args, paths)


# --------------------------------------------------------------------------
# read / attachments / thread
# --------------------------------------------------------------------------

def _save_attachments(message: dict[str, Any], directory: Path) -> list[dict[str, Any]]:
    ensure_dir(directory, 0o700)
    saved = []
    for part in message.get("_attachment_data") or []:
        target = unique_path(directory, safe_filename(part["filename"]))
        target.write_bytes(part["data"])
        try:
            target.chmod(0o600)
        except OSError:
            pass
        saved.append(
            {
                "filename": target.name,
                "path": str(target),
                "size": part["size"],
                "content_type": part["content_type"],
            }
        )
    return saved


def cmd_read(args, paths: Paths) -> int:
    scope = resolve_scope(args, paths, load_registry(paths))
    assert scope.account
    folder = args.folder or scope.folder
    with ImapClient(scope.account, timeout=args.timeout) as client:
        client.select(folder, readonly=not args.mark_seen)
        fetched = client.fetch_message(int(args.uid))
        if args.mark_seen:
            client.set_flags([int(args.uid)], add=["\\Seen"])
    message = parse_message(
        fetched["raw"],
        uid=fetched["uid"],
        flags=fetched["flags"],
        internal_date=fetched["internal_date"],
        size=fetched["size"],
    )
    full_text = message.get("text", "")
    if args.clean:
        message["text"] = message.get("text_clean") or full_text
    display_text = message["text"]
    if args.max_chars and len(display_text) > int(args.max_chars):
        message["text"] = display_text[: int(args.max_chars)].rstrip() + "\n…"
    saved: list[dict[str, Any]] = []
    if args.save_attachments:
        directory = Path(args.save_attachments).expanduser()
        if not directory.is_absolute():
            directory = (scope.mailbox.path if scope.mailbox and scope.mailbox.path else paths.home) / directory
        saved = _save_attachments(message, directory)
        message["saved_attachments"] = saved
    if args.save_eml:
        target = Path(args.save_eml).expanduser()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(fetched["raw"])
        message["saved_eml"] = str(target)
    with open_store(paths) as store:
        store.upsert_messages(scope.account_slug, folder, [message])
        store.save_body(scope.account_slug, folder, int(args.uid), full_text, message.get("html", ""))
    if args.json:
        payload = dict(message)
        payload.pop("_attachment_data", None)
        payload["raw_size"] = len(fetched["raw"])
        emit_json(payload)
    else:
        print(bold(message.get("subject") or "(без темы)"))
        print(f"UID {message['uid']}  {folder}  {human_date(message.get('date'))}")
        sender = message.get("from") or {}
        print(f"От:      {sender.get('name','')} <{sender.get('email','')}>")
        print(f"Кому:    {', '.join(a.get('email','') for a in message.get('to') or [])}")
        if message.get("cc"):
            print(f"Копия:   {', '.join(a.get('email','') for a in message.get('cc') or [])}")
        flags = " ".join(message.get("flags") or [])
        print(f"Флаги:   {flags or '—'}")
        if message.get("attachments"):
            parts = [f"{a['filename']} ({format_size(a['size'])})" for a in message["attachments"]]
            print(f"Вложения: {', '.join(parts)}")
        if saved:
            print(green(f"Сохранено вложений: {len(saved)} -> {saved[0]['path'].rsplit('/',1)[0]}"))
        print(dim("─" * 72))
        print(message.get("text") or dim("(пустое тело)"))
    return EXIT_OK


def cmd_attachments(args, paths: Paths) -> int:
    scope = resolve_scope(args, paths, load_registry(paths))
    assert scope.account
    folder = args.folder or scope.folder
    with ImapClient(scope.account, timeout=args.timeout) as client:
        client.select(folder, readonly=True)
        fetched = client.fetch_message(int(args.uid))
    message = parse_message(fetched["raw"], uid=fetched["uid"], flags=fetched["flags"], size=fetched["size"])
    directory = Path(args.dir or paths.attachments_dir / scope.account_slug / str(args.uid)).expanduser()
    if not directory.is_absolute():
        base = scope.mailbox.path if scope.mailbox and scope.mailbox.path else paths.home
        directory = base / directory
    saved = _save_attachments(message, directory)
    if args.json:
        emit_json({"uid": args.uid, "folder": folder, "attachments": saved})
    else:
        if not saved:
            print(dim("вложений нет"))
        else:
            print(render_table(["файл", "размер", "тип"], [[s["path"], format_size(s["size"]), s["content_type"]] for s in saved]))
    return EXIT_OK


def cmd_thread(args, paths: Paths) -> int:
    scope = resolve_scope(args, paths, load_registry(paths))
    assert scope.account
    folder = args.folder or scope.folder
    with ImapClient(scope.account, timeout=args.timeout) as client:
        client.select(folder, readonly=True)
        fetched = client.fetch_message(int(args.uid))
        root = parse_message(fetched["raw"], uid=fetched["uid"], flags=fetched["flags"], size=fetched["size"])
        subject_norm = root.get("subject_norm") or ""
        try:
            uids = client.search([b"SUBJECT", _quote_bytes(root.get("subject") or "")], charset="UTF-8")
        except ImapError:
            uids = client.search([b"SUBJECT", _quote_bytes(root.get("subject") or "")])
        headers = client.fetch_headers(list(reversed(uids))[:100]) if uids else []
    rows = []
    for message in headers:
        if (message.get("subject_norm") or "") != subject_norm:
            continue
        rows.append(
            {
                "uid": message.get("uid"),
                "date": iso(message.get("date") or message.get("internal_date")),
                "from_email": (message.get("from") or {}).get("email"),
                "from_name": (message.get("from") or {}).get("name"),
                "subject": message.get("subject"),
                "snippet": "",
            }
        )
    if len(rows) < 2:
        with open_store(paths) as store:
            local = store.thread(scope.account_slug, root.get("thread_key") or "")
        known = {row["uid"] for row in rows}
        for row in local:
            if row.get("uid") in known:
                continue
            rows.append(
                {
                    "uid": row.get("uid"),
                    "date": row.get("date_utc"),
                    "from_email": row.get("from_email"),
                    "from_name": row.get("from_name"),
                    "subject": row.get("subject"),
                    "snippet": row.get("snippet") or "",
                }
            )
    rows.sort(key=lambda row: row.get("date") or "")
    if args.json:
        emit_json({"thread_key": root.get("thread_key"), "subject": root.get("subject"), "messages": rows})
    else:
        print(bold(f"Тема: {root.get('subject')}") + dim(f"  писем: {len(rows)}"))
        table = [
            [
                str(row.get("uid")),
                human_date(datetime.fromisoformat(row["date"])) if row.get("date") else "—",
                truncate(row.get("from_name") or row.get("from_email") or "—", 24),
                truncate(row.get("snippet") or "", 50),
            ]
            for row in rows
        ]
        print(render_table(["UID", "Дата", "От", "Фрагмент"], table, max_widths=[8, 16, 24, 50]))
    return EXIT_OK


# --------------------------------------------------------------------------
# flags / move
# --------------------------------------------------------------------------

def _uids(values: Iterable[str]) -> list[int]:
    result = []
    for value in values:
        for token in str(value).replace(",", " ").split():
            if token.isdigit():
                result.append(int(token))
            else:
                raise ConfigError(f"UID must be numeric: {token!r}")
    if not result:
        raise ConfigError("no UIDs given")
    return result


def cmd_mark(args, paths: Paths) -> int:
    scope = resolve_scope(args, paths, load_registry(paths))
    assert scope.account
    folder = args.folder or scope.folder
    add: list[str] = []
    remove: list[str] = []
    if args.seen:
        add.append("\\Seen")
    if args.unseen:
        remove.append("\\Seen")
    if args.flagged:
        add.append("\\Flagged")
    if args.unflagged:
        remove.append("\\Flagged")
    if args.answered:
        add.append("\\Answered")
    if not add and not remove:
        raise ConfigError("укажите --seen/--unseen/--flagged/--unflagged/--answered")
    uids = _uids(args.uids)
    with ImapClient(scope.account, timeout=args.timeout) as client:
        client.select(folder, readonly=False)
        client.set_flags(uids, add=add, remove=remove)
    print(f"{green('ok')} {scope.account.email}/{folder}: {len(uids)} писем, +{add} -{remove}")
    return EXIT_OK


def cmd_move(args, paths: Paths) -> int:
    scope = resolve_scope(args, paths, load_registry(paths))
    assert scope.account
    folder = args.folder or scope.folder
    uids = _uids(args.uids)
    destination = args.to
    if destination in ("archive", "trash", "junk", "sent"):
        destination = destination
    with ImapClient(scope.account, timeout=args.timeout) as client:
        client.select(folder, readonly=False)
        if args.copy:
            client.copy(uids, destination)
        else:
            client.move(uids, destination)
    print(f"{green('ok')} {len(uids)} -> {destination}")
    return EXIT_OK


def cmd_archive(args, paths: Paths) -> int:
    args.to = "archive"
    args.copy = False
    return cmd_move(args, paths)


def cmd_trash(args, paths: Paths) -> int:
    args.to = "trash"
    args.copy = False
    return cmd_move(args, paths)


# --------------------------------------------------------------------------
# check / digest
# --------------------------------------------------------------------------

def _new_uids(
    client: ImapClient,
    folder: str,
    store: Store,
    account: str,
    *,
    initial_days: int | None,
) -> tuple[list[int], dict[str, Any]]:
    status = client.status(folder)
    uidvalidity = status.get("uidvalidity")
    checkpoint = store.checkpoint(account, folder)
    uidnext = status.get("uidnext") or 1
    baseline = False
    if checkpoint and (not checkpoint.get("uidvalidity") or not uidvalidity or checkpoint["uidvalidity"] == uidvalidity):
        last_uid = int(checkpoint["last_uid"])
    else:
        last_uid = int(uidnext) - 1
        baseline = True
    client.select(folder, readonly=True)
    if baseline and initial_days:
        from datetime import timedelta

        since = now_msk().replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=initial_days)
        uids = client.search(["SINCE", imap_date(since)])
        new = list(uids)
    else:
        uids = client.search(["UID", f"{last_uid + 1}:*"])
        new = [uid for uid in uids if uid > last_uid]
    return new, {
        "folder": folder,
        "uidvalidity": uidvalidity,
        "uidnext": uidnext,
        "last_uid": last_uid,
        "baseline": baseline,
        "status": status,
    }


def cmd_check(args, paths: Paths) -> int:
    registry = load_registry(paths)
    scopes: list[Scope] = []
    if args.all:
        for account in registry.enabled():
            scopes.append(Scope(paths, registry, account, None, ["INBOX"]))
    else:
        scope = resolve_scope(args, paths, registry)
        assert scope.account
        scopes.append(scope)
    if args.mailbox and not args.folder:
        mailbox = get_mailbox(paths, args.mailbox)
        scopes[0].folders = list(mailbox.folders)
    results = []
    with open_store(paths) as store:
        for scope in scopes:
            assert scope.account
            account_result = {"account": scope.account.slug, "email": scope.account.email, "folders": []}
            with ImapClient(scope.account, timeout=args.timeout) as client:
                for folder in scope.folders:
                    try:
                        new, meta = _new_uids(
                            client, folder, store, scope.account.slug, initial_days=args.initial_days
                        )
                    except NotFoundError:
                        account_result["folders"].append({"folder": folder, "error": "folder not found"})
                        continue
                    total_new = len(new)
                    has_more = False
                    if args.limit and total_new > args.limit:
                        has_more = True
                        new = new[: args.limit]
                    messages = client.fetch_headers(new) if new else []
                    for message in messages:
                        message["folder"] = folder
                    if messages:
                        store.upsert_messages(scope.account.slug, folder, messages)
                    if not args.peek:
                        last_uid = max(new) if new else max(meta["last_uid"], (meta.get("uidnext") or 1) - 1)
                        store.set_checkpoint(
                            scope.account.slug,
                            folder,
                            last_uid=last_uid,
                            uidvalidity=meta.get("uidvalidity"),
                            last_count=total_new,
                        )
                    account_result["folders"].append(
                        {
                            **{k: v for k, v in meta.items() if k != "status"},
                            "new": total_new,
                            "has_more": has_more,
                            "messages": messages,
                            "inbox": meta["status"],
                        }
                    )
            results.append(account_result)
    if args.json:
        emit_json({"checked_at": now_utc().isoformat(), "accounts": results})
        return EXIT_OK
    total = sum(folder.get("new", 0) for account in results for folder in account["folders"])
    if total == 0:
        print(dim("новых писем нет"))
        for account in results:
            for folder in account["folders"]:
                if folder.get("baseline"):
                    print(dim(f"  {account['email']}/{folder['folder']}: точка отсчёта установлена (UID {folder['last_uid']})"))
        return EXIT_OK
    print(bold(f"Новых писем: {total}") + dim(f"  ({now_utc().astimezone().strftime('%d.%m %H:%M')})"))
    for account in results:
        for folder in account["folders"]:
            if not folder.get("new"):
                continue
            print()
            print(bold(f"{account['email']} / {folder['folder']}") + dim(f"  +{folder['new']}"))
            print_messages(folder["messages"])
            if folder.get("has_more"):
                print(yellow(f"  показаны первые {len(folder['messages'])}; остальные — следующим check"))
    return EXIT_OK


def cmd_digest(args, paths: Paths) -> int:
    since = parse_since(args.since or "24h")
    with open_store(paths) as store:
        rows = store.conn.execute(
            "SELECT account, COUNT(*) AS n, SUM(has_attachments) AS att, "
            "SUM(CASE WHEN flags_json NOT LIKE '%\\\\Seen%' THEN 1 ELSE 0 END) AS unread "
            "FROM messages WHERE date_utc >= ? GROUP BY account ORDER BY n DESC",
            (since.isoformat(),),
        ).fetchall()
        recent = store.conn.execute(
            "SELECT account, folder, uid, subject, from_name, from_email, date_utc, has_attachments "
            "FROM messages WHERE date_utc >= ? ORDER BY date_utc DESC LIMIT ?",
            (since.isoformat(), args.limit),
        ).fetchall()
    data = {
        "since": iso(since),
        "accounts": [dict(row) for row in rows],
        "recent": [dict(row) for row in recent],
    }
    if args.json:
        emit_json(data)
        return EXIT_OK
    if not rows:
        print(dim("в локальном индексе пока нет писем за этот период; запустите mailctl check --all"))
        return EXIT_OK
    print(bold(f"Сводка с {human_date(since)}") + dim("  (по локальному индексу)"))
    print(render_table(
        ["аккаунт", "писем", "непрочит.", "с вложениями"],
        [[row["account"], str(row["n"]), str(row["unread"] or 0), str(row["att"] or 0)] for row in rows],
    ))
    print()
    for row in recent:
        mark = "📎" if row["has_attachments"] else "  "
        print(f"{mark} {human_date(datetime.fromisoformat(row['date_utc']))}  {truncate(row['from_email'] or '', 24):24}  {truncate(row['subject'] or '', 60)}")
    return EXIT_OK


# --------------------------------------------------------------------------
# compose / send
# --------------------------------------------------------------------------

def _split_addresses(values: Iterable[str]) -> list[str]:
    result = []
    for value in values:
        for item in str(value).replace(";", ",").split(","):
            item = item.strip()
            if item:
                result.append(item)
    return result


def cmd_send(args, paths: Paths) -> int:
    scope = resolve_scope(args, paths, load_registry(paths))
    assert scope.account
    body = args.body or ""
    if args.body_file:
        body = Path(args.body_file).read_text(encoding="utf-8")
    html = Path(args.html_file).read_text(encoding="utf-8") if args.html_file else None
    if args.reply_to:
        folder = args.folder or scope.folder
        with ImapClient(scope.account, timeout=args.timeout) as client:
            client.select(folder, readonly=True)
            fetched = client.fetch_message(int(args.reply_to))
        original = parse_message(fetched["raw"], uid=fetched["uid"], flags=fetched["flags"], size=fetched["size"])
        original["_references"] = []
        message = build_reply(
            scope.account,
            original,
            body=body,
            reply_all=args.reply_all,
            attachments=args.attach or [],
        )
        attached: list[str] = [Path(item).name for item in (args.attach or [])]
        recipients = _split_addresses([message.get("To", ""), message.get("Cc", "")])
    else:
        to = _split_addresses(args.to)
        cc = _split_addresses(args.cc)
        bcc = _split_addresses(args.bcc)
        if not to:
            raise ConfigError("нужен --to")
        if not args.subject:
            raise ConfigError("нужен --subject")
        message, attached = compose(
            scope.account,
            to=to,
            cc=cc,
            bcc=bcc,
            subject=args.subject,
            body=body,
            html=html,
            attachments=args.attach or [],
        )
        recipients = to + cc + bcc
    if args.save_eml:
        target = Path(args.save_eml).expanduser()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(message.as_bytes())
        target.chmod(0o600)
        result = {
            "from": scope.account.email,
            "to": message.get("To", ""),
            "cc": message.get("Cc", ""),
            "subject": message.get("Subject", ""),
            "message_id": message.get("Message-ID", ""),
            "saved_eml": str(target),
            "sent": False,
            "dry_run": True,
        }
        if args.json:
            emit_json(result)
        else:
            print(green(f"письмо сохранено: {target}"))
            print("Отправка не выполнялась (--save-eml).")
        return EXIT_OK
    dry_run = not args.yes
    result = send(scope.account, message, recipients=recipients, dry_run=dry_run, timeout=args.timeout)
    result["attachments"] = attached
    if not dry_run:
        # Best effort: keep a copy in Sent.
        try:
            with ImapClient(scope.account, timeout=args.timeout) as client:
                try:
                    sent_folder = client.find_folder("sent").name
                except NotFoundError:
                    sent_folder = "Sent"
                client.append(sent_folder, message.as_bytes())
            result["saved_to_sent"] = True
        except Exception as exc:  # noqa: BLE001 - sending already succeeded
            result["saved_to_sent"] = False
            result["sent_warning"] = str(exc)
    if args.json:
        emit_json(result)
    else:
        if dry_run:
            print(yellow("DRY-RUN: письмо не отправлено. Повторите с --yes."))
        else:
            print(green(f"отправлено: {message.get('Subject')} -> {', '.join(recipients)}"))
            if result.get("saved_to_sent"):
                print(dim("копия сохранена в Sent"))
            elif result.get("sent_warning"):
                print(yellow(f"копия в Sent не сохранена: {result['sent_warning']}"))
        print(f"From: {message.get('From')}")
        print(f"To: {message.get('To')}")
        if message.get("Cc"):
            print(f"Cc: {message.get('Cc')}")
        print(f"Subject: {message.get('Subject')}")
        if attached:
            print(f"Attachments: {', '.join(attached)}")
        print(dim("─" * 72))
        print(body[:4000])
    return EXIT_OK


# --------------------------------------------------------------------------
# mailboxes
# --------------------------------------------------------------------------

def cmd_mailbox_list(args, paths: Paths) -> int:
    mailboxes = list_mailboxes(paths)
    if args.json:
        emit_json({"mailboxes": [mailbox_status(mailbox, paths) for mailbox in mailboxes]})
        return EXIT_OK
    if not mailboxes:
        print(dim("Профилей ящиков пока нет. Создайте: mailctl mailbox init <slug> --account <slug>"))
        return EXIT_OK
    rows = [
        [mailbox.slug, mailbox.title, mailbox.account, ", ".join(mailbox.folders), str(len(mailbox.rules))]
        for mailbox in mailboxes
    ]
    print(render_table(["slug", "название", "аккаунт", "папки", "правил"], rows, max_widths=[24, 30, 24, 28, 6]))
    return EXIT_OK


def cmd_mailbox_init(args, paths: Paths) -> int:
    registry = load_registry(paths)
    account = registry.get(args.account)
    folders = args.folders or ["INBOX"]
    path = create_mailbox(
        paths,
        slug=args.slug,
        account=account.slug,
        account_email=account.email,
        title=args.title or args.slug,
        folders=folders,
        purpose=args.purpose or "",
        overwrite=args.force,
    )
    if args.json:
        emit_json({"created": str(path), "slug": _slugify(args.slug), "account": account.slug})
    else:
        print(green(f"создан профиль ящика: {path}"))
        print(f"  аккаунт: {account.email}; папки: {', '.join(folders)}")
        print(f"  инструкция для чата: {path / 'PROMPT.md'}")
    return EXIT_OK


def cmd_mailbox_show(args, paths: Paths) -> int:
    slug = args.slug
    if not slug:
        slug = find_mailbox_for_path(paths, Path.cwd()) or ""
    if not slug:
        raise ConfigError("укажите slug ящика")
    mailbox = get_mailbox(paths, slug)
    data = mailbox_status(mailbox, paths)
    try:
        account_email = load_registry(paths).get(mailbox.account).email
    except Exception:
        account_email = ""
    data["prompt"] = mailbox_prompt(mailbox, paths, account_email=account_email)
    if args.json:
        emit_json(data)
    else:
        print(bold(f"{mailbox.title}  ({mailbox.slug})"))
        print(f"аккаунт:  {mailbox.account}")
        print(f"папки:    {', '.join(mailbox.folders)}")
        print(f"правил:   {len(mailbox.rules)}")
        print(f"каталог:  {mailbox.path}")
        print(f"назначение: {mailbox.purpose or '—'}")
        if mailbox.rules:
            print("правила:")
            for rule in mailbox.rules:
                print(f"  - {rule.get('name') or rule.get('match')}")
    return EXIT_OK


def cmd_mailbox_prompt(args, paths: Paths) -> int:
    slug = args.slug or find_mailbox_for_path(paths, Path.cwd())
    if not slug:
        raise ConfigError("укажите slug ящика")
    mailbox = get_mailbox(paths, slug)
    try:
        account_email = load_registry(paths).get(mailbox.account).email
    except Exception:
        account_email = ""
    print(mailbox_prompt(mailbox, paths, account_email=account_email))
    return EXIT_OK


# --------------------------------------------------------------------------
# rules processing
# --------------------------------------------------------------------------

def _rule_matches(rule: dict[str, Any], message: dict[str, Any]) -> bool:
    match = rule.get("match") or {}
    for key, expected in match.items():
        if key == "from":
            sender = message.get("from") or {}
            candidates = [sender.get("email", ""), sender.get("name", "")]
            if not any(re.search(str(expected), candidate, re.I) for candidate in candidates):
                return False
            continue
        elif key == "to":
            value = " ".join(address.get("email", "") for address in message.get("to") or [])
        elif key == "subject":
            value = message.get("subject") or ""
        elif key == "has_attachments":
            value = bool(message.get("has_attachments"))
            if isinstance(expected, bool) and value != expected:
                return False
            continue
        else:
            value = str(message.get(key) or "")
        if isinstance(expected, bool):
            if bool(value) != expected:
                return False
            continue
        if not re.search(str(expected), str(value), re.I):
            return False
    return True


def cmd_process(args, paths: Paths) -> int:
    scope = resolve_scope(args, paths, load_registry(paths))
    assert scope.mailbox and scope.account
    mailbox = scope.mailbox
    rules = list(mailbox.rules)
    if not rules:
        print(dim("в профиле нет правил; добавьте их в mailbox.yaml"))
        return EXIT_OK
    folder = args.folder or scope.folder
    with open_store(paths) as store, ImapClient(scope.account, timeout=args.timeout) as client:
        new, meta = _new_uids(client, folder, store, scope.account.slug, initial_days=None)
        messages = client.fetch_headers(new) if new else []
        plan = []
        for message in messages:
            for rule in rules:
                if _rule_matches(rule, message):
                    plan.append({"uid": message["uid"], "subject": message.get("subject"), "rule": rule.get("name") or rule, "actions": rule.get("actions") or []})
                    break
        if not args.yes:
            if args.json:
                emit_json({"dry_run": True, "folder": folder, "new": len(new), "plan": plan})
            else:
                print(yellow(f"DRY-RUN: новых {len(new)}, под правила подпадают {len(plan)}"))
                for item in plan:
                    print(f"  UID {item['uid']}: {truncate(item['subject'] or '', 60)} -> {item['rule']}: {item['actions']}")
                if plan:
                    print("Применить: mailctl process --mailbox " + mailbox.slug + " --yes")
            return EXIT_OK
        applied = []
        for item in plan:
            uid = item["uid"]
            for action in item["actions"]:
                if isinstance(action, str):
                    if action == "mark_seen":
                        client.set_flags([uid], add=["\\Seen"])
                    elif action == "flag":
                        client.set_flags([uid], add=["\\Flagged"])
                    elif action == "archive":
                        client.move([uid], "archive")
                        break
                    elif action == "trash" and args.allow_delete:
                        client.move([uid], "trash")
                        break
                elif isinstance(action, dict) and "move" in action:
                    client.move([uid], str(action["move"]))
                    break
            applied.append(item)
        if not args.peek:
            last_uid = max(new) if new else meta["last_uid"]
            store.set_checkpoint(
                scope.account.slug, folder, last_uid=last_uid,
                uidvalidity=meta.get("uidvalidity"), last_count=len(new),
            )
    if args.json:
        emit_json({"dry_run": False, "folder": folder, "new": len(new), "applied": applied})
    else:
        print(green(f"обработано: {len(applied)} из {len(new)} новых"))
    return EXIT_OK


# --------------------------------------------------------------------------
# store
# --------------------------------------------------------------------------

def cmd_store(args, paths: Paths) -> int:
    with open_store(paths) as store:
        if args.store_command == "stats":
            data = store.stats()
            if args.json:
                emit_json(data)
            else:
                print(bold(f"Локальный индекс: {data['messages']} писем"))
                if data["accounts"]:
                    print(render_table(["аккаунт", "писем"], [[row["account"], str(row["n"])] for row in data["accounts"]]))
                if data["checkpoints"]:
                    print()
                    print(render_table(
                        ["аккаунт", "папка", "last_uid", "последняя проверка"],
                        [[row["account"], row["folder"], str(row["last_uid"]), row["last_run"] or "—"] for row in data["checkpoints"]],
                    ))
            return EXIT_OK
        if args.store_command == "search":
            data = store.search(args.query, account=args.account, folder=args.folder, limit=args.limit)
            if args.json:
                emit_json({"messages": data})
            else:
                print(render_table(
                    ["аккаунт", "UID", "дата", "от", "тема"],
                    [[row["account"], str(row["uid"]), human_date(datetime.fromisoformat(row["date_utc"])) if row.get("date_utc") else "—",
                      truncate(row.get("from_email") or "", 22), truncate(row.get("subject") or "", 52)] for row in data],
                    max_widths=[20, 8, 16, 22, 52],
                ))
            return EXIT_OK
        if args.store_command == "reset":
            if not args.account:
                raise ConfigError("укажите --account")
            store.reset_checkpoint(args.account, args.folder or "INBOX")
            print(green("checkpoint сброшен"))
            return EXIT_OK
    raise ConfigError("unknown store command")


# --------------------------------------------------------------------------
# doctor
# --------------------------------------------------------------------------

def cmd_doctor(args, paths: Paths) -> int:
    checks: list[dict[str, Any]] = []

    def add(name: str, ok: bool, detail: str = "") -> None:
        checks.append({"check": name, "ok": ok, "detail": detail})

    add("workspace", paths.home.exists(), str(paths.home))
    add("accounts.yaml", paths.accounts_file.exists(), str(paths.accounts_file))
    add("kdbx", kdbx_available(), shutil.which("kdbx") or "not installed")
    add("state db", paths.db_path.parent.exists() and os.access(paths.db_path.parent, os.W_OK), str(paths.db_path))
    add("mailboxes dir", paths.mailboxes_dir.exists(), str(paths.mailboxes_dir))
    registry = load_registry(paths)
    add("accounts", bool(registry.accounts), f"{len(registry.accounts)} configured")
    for account in registry.accounts.values():
        add(f"secret:{account.slug}", in_keepass(account), describe_secret(account))
        if args.accounts and account.enabled:
            code = test_account(account, paths, as_json=True, silent=True, timeout=args.timeout)
            add(f"connect:{account.slug}", code == EXIT_OK, "IMAP login" if code == EXIT_OK else "see accounts test")
    if args.json:
        emit_json({"checks": checks, "ok": all(item["ok"] for item in checks if not item["check"].startswith("secret:"))})
    else:
        for item in checks:
            mark = green("ok  ") if item["ok"] else yellow("warn")
            print(f"{mark} {item['check']:24} {item['detail']}")
        if any(not item["ok"] for item in checks):
            print(yellow("\nЕсть предупреждения; для боевой работы нужны зелёные secret:* и accounts test."))
    return EXIT_OK


# --------------------------------------------------------------------------
# parser
# --------------------------------------------------------------------------


_SUBCOMMANDS = {
    "accounts", "folders", "list", "search", "read", "attachments", "thread",
    "mark", "move", "archive", "trash", "check", "digest", "send", "mailbox",
    "process", "store", "doctor",
}
_GLOBAL_BOOL = {"--json", "--no-color", "--verbose"}
_GLOBAL_VALUE = {"--home", "--config", "--timeout", "--mailbox", "--account", "-a", "--folder", "-f"}


def _normalize_argv(argv: list[str]) -> list[str]:
    """Allow global options after the subcommand: `mailctl list --account x`."""
    try:
        index = next(i for i, token in enumerate(argv) if token in _SUBCOMMANDS)
    except StopIteration:
        return argv
    # `mailbox init` has its own --account (the account a profile points at);
    # do not steal it for the global scope.
    if argv[index] == "mailbox" and index + 1 < len(argv) and argv[index + 1] == "init":
        return argv
    before, after = argv[:index], argv[index + 1 :]
    moved: list[str] = []
    rest: list[str] = []
    cursor = 0
    while cursor < len(after):
        token = after[cursor]
        if token in _GLOBAL_BOOL:
            moved.append(token)
            cursor += 1
        elif token in _GLOBAL_VALUE:
            moved.append(token)
            if cursor + 1 < len(after):
                moved.append(after[cursor + 1])
                cursor += 2
            else:
                cursor += 1
        else:
            rest.append(token)
            cursor += 1
    return before + moved + [argv[index]] + rest

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mailctl",
        description="IMAP-клиент рабочего пространства e-mail: несколько ящиков, KeePass, чаты-интерфейсы.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent(
            """\
            Примеры:
              mailctl accounts list
              mailctl accounts test --all
              mailctl list --account er-ka-mail-ru --limit 10
              mailctl check --all
              mailctl read --mailbox amn-control 31475
              mailctl search --mailbox amn-control "счёт" --since 30d
              mailctl mailbox init amn-control --account amn-control-info --title "АМН — контроль"
              mailctl mailbox prompt amn-control
            """
        ),
    )
    parser.add_argument("--home", help="каталог рабочего пространства (по умолчанию — каталог mailctl)")
    parser.add_argument("--config", help="путь к accounts.yaml")
    parser.add_argument("--json", action="store_true", help="машиночитаемый вывод")
    parser.add_argument("--no-color", action="store_true", help="без ANSI-цветов")
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--timeout", type=int, default=45, help="таймаут IMAP/SMTP, сек")
    parser.add_argument("--mailbox", help="профиль ящика (mailboxes/<slug>)")
    parser.add_argument("--account", "-a", help="аккаунт: slug или email")
    parser.add_argument("--folder", "-f", help="папка (по умолчанию из профиля или INBOX)")
    parser.add_argument("--version", action="version", version=f"mailctl {__version__}")

    sub = parser.add_subparsers(dest="command", required=True)

    accounts = sub.add_parser("accounts", help="реестр аккаунтов")
    accounts_sub = accounts.add_subparsers(dest="accounts_command", required=True)
    p = accounts_sub.add_parser("list", help="список аккаунтов")
    p.set_defaults(func=cmd_accounts_list)
    p = accounts_sub.add_parser("show", help="карточка аккаунта")
    p.add_argument("account")
    p.set_defaults(func=cmd_accounts_show)
    p = accounts_sub.add_parser("add", help="добавить аккаунт")
    p.add_argument("--email", required=True)
    p.add_argument("--provider")
    p.add_argument("--slug")
    p.add_argument("--label")
    p.add_argument("--username")
    p.add_argument("--secret-entry")
    p.add_argument("--imap-host")
    p.add_argument("--imap-port", type=int)
    p.add_argument("--smtp-host")
    p.add_argument("--smtp-port", type=int)
    p.add_argument("--notes", default="")
    p.add_argument("--disabled", action="store_true")
    p.add_argument("--no-test", action="store_true")
    p.set_defaults(func=cmd_accounts_add)
    p = accounts_sub.add_parser("test", help="проверить IMAP-вход")
    p.add_argument("account", nargs="?")
    p.add_argument("--all", action="store_true")
    p.set_defaults(func=cmd_accounts_test)
    p = accounts_sub.add_parser("remove", help="удалить профиль аккаунта")
    p.add_argument("account")
    p.add_argument("--yes", action="store_true")
    p.set_defaults(func=cmd_accounts_remove)
    p = accounts_sub.add_parser("set-secret", help="записать пароль приложения в KeePass")
    p.add_argument("account")
    p.add_argument("--entry", help="имя записи KeePass (по умолчанию IMAP — email)")
    p.add_argument("--stdin", dest="password_stdin", action="store_true", help="читать пароль из stdin")
    p.set_defaults(func=cmd_accounts_set_secret)
    p = accounts_sub.add_parser("discover", help="найти почтовые логины в KeePass")
    p.add_argument("--group", default="Почта")
    p.set_defaults(func=cmd_accounts_discover)

    p = sub.add_parser("folders", help="папки аккаунта")
    p.add_argument("--counts", action="store_true")
    p.add_argument("--save-map", action="store_true", help="сохранить роли папок в accounts.yaml")
    p.set_defaults(func=cmd_folders)

    p = sub.add_parser("list", help="последние письма")
    p.add_argument("--unread", action="store_true")
    p.add_argument("--flagged", action="store_true")
    p.add_argument("--since")
    p.add_argument("--before")
    p.add_argument("--from", dest="from_filter")
    p.add_argument("--subject", dest="subject_filter")
    p.add_argument("--query")
    p.add_argument("--has-attachment", action="store_true")
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--offset", type=int, default=0)
    p.add_argument("--no-cache", action="store_true")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("search", help="поиск писем")
    p.add_argument("query", nargs="?")
    p.add_argument("--unread", action="store_true")
    p.add_argument("--flagged", action="store_true")
    p.add_argument("--since")
    p.add_argument("--before")
    p.add_argument("--from", dest="from_filter")
    p.add_argument("--subject", dest="subject_filter")
    p.add_argument("--has-attachment", action="store_true")
    p.add_argument("--limit", type=int, default=30)
    p.add_argument("--offset", type=int, default=0)
    p.add_argument("--no-cache", action="store_true")
    p.set_defaults(func=cmd_search)

    p = sub.add_parser("read", help="прочитать письмо")
    p.add_argument("uid")
    p.add_argument("--clean", action="store_true", help="убрать цитаты предыдущей переписки")
    p.add_argument("--max-chars", type=int, default=12000)
    p.add_argument("--save-attachments", dest="save_attachments", metavar="DIR")
    p.add_argument("--save-eml", dest="save_eml", metavar="FILE")
    p.add_argument("--mark-seen", action="store_true")
    p.set_defaults(func=cmd_read)

    p = sub.add_parser("attachments", help="сохранить вложения письма")
    p.add_argument("uid")
    p.add_argument("--dir")
    p.set_defaults(func=cmd_attachments)

    p = sub.add_parser("thread", help="переписка (thread) вокруг письма")
    p.add_argument("uid")
    p.set_defaults(func=cmd_thread)

    p = sub.add_parser("mark", help="флаги письма")
    p.add_argument("uids", nargs="+")
    p.add_argument("--seen", action="store_true")
    p.add_argument("--unseen", action="store_true")
    p.add_argument("--flagged", action="store_true")
    p.add_argument("--unflagged", action="store_true")
    p.add_argument("--answered", action="store_true")
    p.set_defaults(func=cmd_mark)

    p = sub.add_parser("move", help="переместить письма")
    p.add_argument("uids", nargs="+")
    p.add_argument("--to", required=True)
    p.add_argument("--copy", action="store_true")
    p.set_defaults(func=cmd_move)

    p = sub.add_parser("archive", help="в архив")
    p.add_argument("uids", nargs="+")
    p.set_defaults(func=cmd_archive)

    p = sub.add_parser("trash", help="в корзину")
    p.add_argument("uids", nargs="+")
    p.set_defaults(func=cmd_trash)

    p = sub.add_parser("check", help="проверить новую почту")
    p.add_argument("--all", action="store_true", help="все включённые аккаунты")
    p.add_argument("--limit", type=int, default=50, help="сколько новых писем показать за раз")
    p.add_argument("--initial-days", type=int, default=0, help="при первом запуске взять письма за N дней")
    p.add_argument("--peek", action="store_true", help="не сдвигать точку отсчёта")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("digest", help="сводка по локальному индексу")
    p.add_argument("--since", default="24h")
    p.add_argument("--limit", type=int, default=30)
    p.set_defaults(func=cmd_digest)

    p = sub.add_parser("send", help="отправить письмо (по умолчанию dry-run)")
    p.add_argument("--to", action="append", default=[])
    p.add_argument("--cc", action="append", default=[])
    p.add_argument("--bcc", action="append", default=[])
    p.add_argument("--subject")
    p.add_argument("--body", default="")
    p.add_argument("--body-file")
    p.add_argument("--html-file")
    p.add_argument("--attach", action="append", default=[])
    p.add_argument("--reply-to", metavar="UID")
    p.add_argument("--reply-all", action="store_true")
    p.add_argument("--yes", action="store_true", help="реально отправить")
    p.add_argument("--save-eml", metavar="FILE", help="сохранить письмо в .eml и не отправлять")
    p.set_defaults(func=cmd_send)

    mailbox = sub.add_parser("mailbox", help="профили ящиков (чаты-интерфейсы)")
    mailbox_sub = mailbox.add_subparsers(dest="mailbox_command", required=True)
    p = mailbox_sub.add_parser("list")
    p.set_defaults(func=cmd_mailbox_list)
    p = mailbox_sub.add_parser("init")
    p.add_argument("slug")
    p.add_argument("--account", required=True)
    p.add_argument("--title")
    p.add_argument("--folders", nargs="+")
    p.add_argument("--purpose", default="")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_mailbox_init)
    p = mailbox_sub.add_parser("show")
    p.add_argument("slug", nargs="?")
    p.set_defaults(func=cmd_mailbox_show)
    p = mailbox_sub.add_parser("prompt")
    p.add_argument("slug", nargs="?")
    p.set_defaults(func=cmd_mailbox_prompt)

    p = sub.add_parser("process", help="применить правила ящика к новым письмам")
    p.add_argument("--yes", action="store_true")
    p.add_argument("--allow-delete", action="store_true")
    p.add_argument("--peek", action="store_true")
    p.set_defaults(func=cmd_process)

    p = sub.add_parser("store", help="локальный индекс")
    store_sub = p.add_subparsers(dest="store_command", required=True)
    sp = store_sub.add_parser("stats")
    sp.set_defaults(func=cmd_store)
    sp = store_sub.add_parser("search")
    sp.add_argument("query")
    sp.add_argument("--acct", dest="account")
    sp.add_argument("--limit", type=int, default=30)
    sp.set_defaults(func=cmd_store)
    sp = store_sub.add_parser("reset")
    sp.add_argument("--acct", dest="account")
    sp.set_defaults(func=cmd_store)

    p = sub.add_parser("doctor", help="проверка окружения и доступов")
    p.add_argument("--accounts", action="store_true", help="проверить вход во все аккаунты")
    p.set_defaults(func=cmd_doctor)

    return parser


def main(argv: list[str] | None = None) -> int:
    global USE_COLOR
    parser = build_parser()
    args = parser.parse_args(_normalize_argv(list(argv) if argv is not None else sys.argv[1:]))
    if args.no_color:
        USE_COLOR = False
    if args.verbose:
        os.environ.setdefault("MAILCTL_VERBOSE", "1")
    try:
        paths = Paths.discover(args.home, args.config)
        return int(args.func(args, paths))
    except ConfigError as exc:
        print(red(f"error: {exc}"), file=sys.stderr)
        return EXIT_USAGE
    except SecretError as exc:
        print(red(f"secret: {exc}"), file=sys.stderr)
        return EXIT_AUTH
    except AuthError as exc:
        print(red(f"auth: {exc}"), file=sys.stderr)
        return EXIT_AUTH
    except NetworkError as exc:
        print(red(f"network: {exc}"), file=sys.stderr)
        return EXIT_NETWORK
    except NotFoundError as exc:
        print(red(f"not found: {exc}"), file=sys.stderr)
        return EXIT_NOT_FOUND
    except ImapError as exc:
        print(red(f"imap: {exc}"), file=sys.stderr)
        return EXIT_ERROR
    except SmtpError as exc:
        print(red(f"smtp: {exc}"), file=sys.stderr)
        return EXIT_ERROR
    except FileExistsError as exc:
        print(red(f"error: {exc}"), file=sys.stderr)
        return EXIT_USAGE
    except KeyboardInterrupt:
        print("\nпрервано", file=sys.stderr)
        return 130
    except Exception as exc:  # noqa: BLE001
        if os.environ.get("MAILCTL_VERBOSE"):
            raise
        print(red(f"error: {type(exc).__name__}: {exc}"), file=sys.stderr)
        return EXIT_ERROR
