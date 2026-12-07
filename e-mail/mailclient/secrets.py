"""Secret resolution.

Passwords are never stored in this workspace. By default they are read from
KeePass through the ``kdbx`` CLI. A legacy JSON file and environment variables
are supported for migration only.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

from .config import Account


class SecretError(RuntimeError):
    pass


_CACHE: dict[str, str] = {}


def _run(command: list[str], timeout: int = 30) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        raise SecretError(f"command not found: {command[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise SecretError(f"secret backend timed out after {timeout}s") from exc


def kdbx_available() -> bool:
    return shutil.which("kdbx") is not None


def kdbx_entry_exists(entry: str) -> bool:
    if not kdbx_available():
        return False
    result = _run(["kdbx", "show", entry], timeout=20)
    return result.returncode == 0


def in_keepass(account: Account) -> bool:
    secret = account.secret or {}
    if secret.get("backend") != "kdbx":
        return False
    return kdbx_entry_exists(str(secret.get("entry", "")))


def get_password(account: Account, timeout: int = 30) -> str:
    """Return the IMAP/SMTP password (normally an application password)."""
    secret = dict(account.secret or {})
    backend = (secret.get("backend") or "kdbx").lower()
    cache_key = f"{account.slug}:{backend}:{secret.get('entry') or secret.get('env') or secret.get('path')}"

    if backend == "kdbx":
        entry = str(secret.get("entry") or "").strip()
        if not entry:
            raise SecretError(
                f"{account.slug}: secret.entry is empty; add the application password to KeePass "
                f"and point accounts.yaml at it"
            )
        if not kdbx_available():
            raise SecretError("kdbx CLI is not installed; cannot read the application password")
        result = _run(["kdbx", "pass", entry], timeout=timeout)
        if result.returncode != 0:
            message = (result.stderr or result.stdout or "").strip()
            raise SecretError(
                f"{account.slug}: no KeePass entry {entry!r} ({message or 'kdbx error'}). "
                f"Create it with: mailctl accounts set-secret {account.slug} --stdin"
            )
        password = result.stdout.rstrip("\r\n")
        if not password:
            raise SecretError(f"{account.slug}: KeePass entry {entry!r} has an empty password")
    elif backend == "env":
        name = str(secret.get("env") or "")
        password = os.environ.get(name, "")
        if not password:
            raise SecretError(f"{account.slug}: environment variable {name} is empty")
    elif backend == "file":
        path = Path(str(secret.get("path") or "")).expanduser()
        key = str(secret.get("key") or "password")
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            password = str(data[key])
        except Exception as exc:
            raise SecretError(f"{account.slug}: cannot read secret file {path}: {exc}") from exc
    elif backend == "command":
        command = secret.get("command")
        if isinstance(command, str):
            command = ["sh", "-c", command]
        if not isinstance(command, list) or not command:
            raise SecretError(f"{account.slug}: secret.command must be a non-empty list")
        result = _run([str(part) for part in command], timeout=timeout)
        if result.returncode != 0:
            raise SecretError(f"{account.slug}: secret command failed: {result.stderr.strip()}")
        password = result.stdout.rstrip("\r\n")
    else:
        raise SecretError(f"{account.slug}: unsupported secret backend {backend!r}")

    if not password:
        raise SecretError(f"{account.slug}: resolved an empty password")
    _CACHE[cache_key] = password
    return password


def describe_secret(account: Account) -> str:
    secret = account.secret or {}
    backend = secret.get("backend") or "kdbx"
    if backend == "kdbx":
        entry = secret.get("entry") or "?"
        state = "ok" if kdbx_entry_exists(str(entry)) else "missing"
        return f"kdbx:{entry} [{state}]"
    if backend == "env":
        name = secret.get("env") or "?"
        return f"env:{name} [{'set' if os.environ.get(str(name)) else 'empty'}]"
    if backend == "file":
        return f"file:{secret.get('path')}"
    return str(backend)


def clear_cache() -> None:
    _CACHE.clear()
