#!/opt/kdbx-venv/bin/python
"""Write an application password into KeePass without exposing it in argv.

Input (stdin, JSON): {"title", "username", "password", "url", "group", "notes"}
The password is never printed. A rolling .bak copy is kept next to the vault.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

from pykeepass import PyKeePass

DB = Path("/root/ka_baza/rukazax.kdbx")
PW_FILE = Path("/root/.x1o/kdbx-pass")


def main() -> int:
    try:
        request = json.load(sys.stdin)
    except Exception as exc:  # noqa: BLE001
        print(f"invalid input: {exc}", file=sys.stderr)
        return 2
    title = str(request.get("title") or "").strip()
    password = str(request.get("password") or "")
    if not title or not password:
        print("title and password are required", file=sys.stderr)
        return 2
    username = str(request.get("username") or "")
    url = str(request.get("url") or "")
    notes = str(request.get("notes") or "")
    group_name = str(request.get("group") or "Почта")

    if not DB.exists() or not PW_FILE.exists():
        print("KeePass database or password file not found", file=sys.stderr)
        return 2
    master = PW_FILE.read_text(encoding="utf-8").strip()
    kp = PyKeePass(str(DB), password=master)

    group = kp.find_groups(name=group_name, first=True)
    if group is None:
        group = kp.add_group(kp.root_group, group_name)

    entry = kp.find_entries(title=title, first=True)
    if entry is None:
        entry = kp.add_entry(group, title, username, password, url=url, notes=notes)
    else:
        entry.username = username
        entry.password = password
        if url:
            entry.url = url
        if notes:
            entry.notes = notes

    backup_dir = DB.parent / ".backups"
    backup_dir.mkdir(mode=0o700, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    shutil.copy2(DB, backup_dir / f"{DB.stem}-{stamp}.kdbx")
    backups = sorted(backup_dir.glob(f"{DB.stem}-*.kdbx"))
    for old in backups[:-5]:
        try:
            old.unlink()
        except OSError:
            pass

    kp.save()
    os.chmod(DB, 0o600)
    print(f"ok: {title}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
