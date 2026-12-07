"""Configuration: accounts, paths and mailbox profiles.

The account registry is intentionally secret-free: it only stores a pointer to a
KeePass entry (or env var). Mail content and state live under ``var/``.
"""

from __future__ import annotations

import os
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

ROLE_NAMES = {
    "inbox": ("inbox", "входящие"),
    "sent": ("sent", "sent mail", "sent items", "отправленные"),
    "drafts": ("drafts", "черновики"),
    "trash": ("trash", "deleted", "deleted items", "удалённые", "удаленные", "корзина"),
    "junk": ("junk", "spam", "спам", "нежелательная почта"),
    "archive": ("archive", "архив", "all mail"),
    "flagged": ("flagged", "важные", "помеченные"),
}

PROVIDERS: dict[str, dict[str, Any]] = {
    "yandex": {
        "imap": {"host": "imap.yandex.ru", "port": 993, "ssl": True},
        "smtp": {"host": "smtp.yandex.ru", "port": 465, "ssl": True},
        "domains": ("yandex.ru", "yandex.com", "ya.ru", "narod.ru"),
    },
    "mailru": {
        "imap": {"host": "imap.mail.ru", "port": 993, "ssl": True},
        "smtp": {"host": "smtp.mail.ru", "port": 465, "ssl": True},
        "domains": ("mail.ru", "inbox.ru", "bk.ru", "list.ru", "internet.ru"),
    },
    "gmail": {
        "imap": {"host": "imap.gmail.com", "port": 993, "ssl": True},
        "smtp": {"host": "smtp.gmail.com", "port": 465, "ssl": True},
        "domains": ("gmail.com", "googlemail.com"),
    },
    "outlook": {
        "imap": {"host": "outlook.office365.com", "port": 993, "ssl": True},
        "smtp": {"host": "smtp.office365.com", "port": 587, "ssl": False, "starttls": True},
        "domains": ("outlook.com", "hotmail.com", "live.com", "msn.com"),
    },
    "isk-areal": {
        "imap": {"host": "mx1.isk-areal.ru", "port": 993, "ssl": True},
        "smtp": {"host": "mx1.isk-areal.ru", "port": 465, "ssl": True},
        "domains": ("isk-areal.ru",),
    },
}


class ConfigError(RuntimeError):
    pass


def _slugify(value: str) -> str:
    value = value.lower().strip()
    value = value.replace("@", "-at-")
    value = re.sub(r"[^a-z0-9._-]+", "-", value)
    value = re.sub(r"-{2,}", "-", value).strip("-._")
    return value or "mailbox"


def guess_provider(email: str) -> str:
    domain = email.rsplit("@", 1)[-1].lower()
    for name, preset in PROVIDERS.items():
        if domain in preset["domains"]:
            return name
    return "generic"


def provider_preset(provider: str) -> dict[str, Any]:
    return PROVIDERS.get(provider, {})


@dataclass
class Paths:
    home: Path
    accounts_file: Path
    state_dir: Path
    db_path: Path
    mailboxes_dir: Path
    var_dir: Path
    attachments_dir: Path
    cache_dir: Path

    @classmethod
    def discover(cls, home: str | Path | None = None, config: str | Path | None = None) -> "Paths":
        root = Path(
            home or os.environ.get("MAILCTL_HOME") or Path(__file__).resolve().parent.parent
        ).expanduser().resolve()
        accounts = Path(config).expanduser().resolve() if config else root / "accounts.yaml"
        state = root / "state"
        var = root / "var"
        paths = cls(
            home=root,
            accounts_file=accounts,
            state_dir=state,
            db_path=state / "mailctl.sqlite3",
            mailboxes_dir=root / "mailboxes",
            var_dir=var,
            attachments_dir=var / "attachments",
            cache_dir=var / "cache",
        )
        for directory, mode in (
            (root, 0o755),
            (state, 0o700),
            (var, 0o700),
            (paths.attachments_dir, 0o700),
            (paths.cache_dir, 0o700),
            (paths.mailboxes_dir, 0o755),
        ):
            directory.mkdir(parents=True, exist_ok=True)
            try:
                directory.chmod(mode)
            except OSError:
                pass
        return paths


@dataclass
class Account:
    slug: str
    email: str
    label: str = ""
    provider: str = "generic"
    username: str = ""
    imap: dict[str, Any] = field(default_factory=dict)
    smtp: dict[str, Any] = field(default_factory=dict)
    secret: dict[str, Any] = field(default_factory=dict)
    folders: dict[str, str] = field(default_factory=dict)
    options: dict[str, Any] = field(default_factory=dict)
    enabled: bool = True
    notes: str = ""
    created_at: str = ""

    def __post_init__(self) -> None:
        self.email = self.email.strip()
        self.username = (self.username or self.email).strip()
        self.label = self.label or self.email
        if not self.slug:
            self.slug = _slugify(self.email)
        if not self.provider or self.provider == "generic":
            self.provider = guess_provider(self.email)
        preset = provider_preset(self.provider)
        if not self.imap and preset:
            self.imap = dict(preset["imap"])
        if not self.smtp and preset:
            self.smtp = dict(preset["smtp"])
        self.imap.setdefault("port", 993)
        self.imap.setdefault("ssl", True)
        self.smtp.setdefault("port", 465)
        self.smtp.setdefault("ssl", True)
        if not self.secret:
            self.secret = {"backend": "kdbx", "entry": f"IMAP — {self.email}"}

    @property
    def host(self) -> str:
        return str(self.imap.get("host") or "")

    def folder(self, role: str) -> str | None:
        role = role.lower()
        if role in self.folders:
            return self.folders[role]
        return None

    def folder_candidates(self, role: str) -> list[str]:
        known = self.folder(role)
        names = list(ROLE_NAMES.get(role, (role,)))
        return [known] + names if known else names

    def to_dict(self) -> dict[str, Any]:
        return {
            "email": self.email,
            "label": self.label,
            "provider": self.provider,
            "username": self.username,
            "imap": self.imap,
            "smtp": self.smtp,
            "secret": self.secret,
            "folders": self.folders,
            "options": self.options,
            "enabled": self.enabled,
            "notes": self.notes,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, slug: str, data: dict[str, Any]) -> "Account":
        return cls(slug=slug, **{k: v for k, v in data.items() if k in cls.__dataclass_fields__})


@dataclass
class Registry:
    path: Path
    defaults: dict[str, Any]
    accounts: dict[str, Account]

    def get(self, key: str) -> Account:
        if key in self.accounts:
            return self.accounts[key]
        lowered = key.lower()
        for account in self.accounts.values():
            if account.email.lower() == lowered or account.username.lower() == lowered:
                return account
        raise ConfigError(f"unknown account: {key}")

    def enabled(self) -> list[Account]:
        return [a for a in self.accounts.values() if a.enabled]

    def save(self) -> None:
        payload = {
            "version": 1,
            "defaults": self.defaults,
            "accounts": {slug: account.to_dict() for slug, account in self.accounts.items()},
        }
        text = yaml.safe_dump(payload, allow_unicode=True, sort_keys=False, width=120)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".accounts-", dir=str(self.path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(text)
            os.chmod(tmp, 0o600)
            os.replace(tmp, self.path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)


def load_registry(paths: Paths) -> Registry:
    if not paths.accounts_file.exists():
        return Registry(path=paths.accounts_file, defaults={}, accounts={})
    try:
        data = yaml.safe_load(paths.accounts_file.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise ConfigError(f"cannot parse {paths.accounts_file}: {exc}") from exc
    accounts = {
        slug: Account.from_dict(slug, item or {})
        for slug, item in (data.get("accounts") or {}).items()
    }
    return Registry(path=paths.accounts_file, defaults=data.get("defaults") or {}, accounts=accounts)


# --------------------------------------------------------------------------
# mailbox profiles
# --------------------------------------------------------------------------

@dataclass
class Mailbox:
    slug: str
    title: str
    account: str
    folders: list[str] = field(default_factory=list)
    purpose: str = ""
    rules: list[dict[str, Any]] = field(default_factory=list)
    options: dict[str, Any] = field(default_factory=dict)
    path: Path | None = None

    @classmethod
    def load(cls, path: Path) -> "Mailbox":
        data = yaml.safe_load((path / "mailbox.yaml").read_text(encoding="utf-8")) or {}
        slug = data.get("slug") or path.name
        return cls(
            slug=slug,
            title=data.get("title") or slug,
            account=data["account"],
            folders=list(data.get("folders") or ["INBOX"]),
            purpose=data.get("purpose") or "",
            rules=list(data.get("rules") or []),
            options=data.get("options") or {},
            path=path,
        )


def list_mailboxes(paths: Paths) -> list[Mailbox]:
    result: list[Mailbox] = []
    if not paths.mailboxes_dir.exists():
        return result
    for child in sorted(paths.mailboxes_dir.iterdir()):
        if child.is_dir() and (child / "mailbox.yaml").exists():
            try:
                result.append(Mailbox.load(child))
            except Exception:
                continue
    return result


def get_mailbox(paths: Paths, slug: str) -> Mailbox:
    path = paths.mailboxes_dir / slug
    if not (path / "mailbox.yaml").exists():
        for mailbox in list_mailboxes(paths):
            if mailbox.slug == slug:
                return mailbox
        raise ConfigError(f"unknown mailbox profile: {slug}")
    return Mailbox.load(path)
