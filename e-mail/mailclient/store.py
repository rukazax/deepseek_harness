"""Local SQLite index: header cache, checkpoints, full-text search.

The index is a cache, never the source of truth: every command can fall back to
IMAP. It makes ``check`` incremental and lets the control chat search across
mailboxes without re-downloading everything.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from .util import now_utc

SCHEMA = """
CREATE TABLE IF NOT EXISTS messages (
    account TEXT NOT NULL,
    folder TEXT NOT NULL,
    uid INTEGER NOT NULL,
    uidvalidity INTEGER,
    message_id TEXT,
    thread_key TEXT,
    subject TEXT,
    subject_norm TEXT,
    from_name TEXT,
    from_email TEXT,
    to_json TEXT,
    cc_json TEXT,
    date_utc TEXT,
    internal_date TEXT,
    size INTEGER,
    flags_json TEXT,
    has_attachments INTEGER DEFAULT 0,
    snippet TEXT,
    body_text TEXT,
    updated_at TEXT,
    PRIMARY KEY (account, folder, uid)
);
CREATE INDEX IF NOT EXISTS idx_messages_account_date ON messages(account, date_utc DESC);
CREATE INDEX IF NOT EXISTS idx_messages_thread ON messages(account, thread_key);
CREATE INDEX IF NOT EXISTS idx_messages_message_id ON messages(message_id);

CREATE TABLE IF NOT EXISTS checkpoints (
    account TEXT NOT NULL,
    folder TEXT NOT NULL,
    uidvalidity INTEGER,
    last_uid INTEGER NOT NULL DEFAULT 0,
    last_run TEXT,
    last_count INTEGER DEFAULT 0,
    PRIMARY KEY (account, folder)
);

CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account TEXT,
    folder TEXT,
    action TEXT,
    started_at TEXT,
    finished_at TEXT,
    found INTEGER DEFAULT 0,
    note TEXT
);
"""


class Store:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(path), timeout=30)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=NORMAL")
        self.conn.executescript(SCHEMA)
        self.conn.commit()
        try:
            path.chmod(0o600)
        except OSError:
            pass

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> "Store":
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()

    # -- messages ----------------------------------------------------------

    def upsert_messages(self, account: str, folder: str, rows: Iterable[dict[str, Any]]) -> int:
        count = 0
        now = now_utc().isoformat()
        for row in rows:
            self.conn.execute(
                """
                INSERT INTO messages (
                    account, folder, uid, uidvalidity, message_id, thread_key,
                    subject, subject_norm, from_name, from_email, to_json, cc_json,
                    date_utc, internal_date, size, flags_json, has_attachments,
                    snippet, body_text, updated_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(account, folder, uid) DO UPDATE SET
                    message_id=excluded.message_id,
                    thread_key=excluded.thread_key,
                    subject=excluded.subject,
                    subject_norm=excluded.subject_norm,
                    from_name=excluded.from_name,
                    from_email=excluded.from_email,
                    to_json=excluded.to_json,
                    cc_json=excluded.cc_json,
                    date_utc=excluded.date_utc,
                    internal_date=excluded.internal_date,
                    size=excluded.size,
                    flags_json=excluded.flags_json,
                    has_attachments=excluded.has_attachments,
                    snippet=COALESCE(excluded.snippet, messages.snippet),
                    body_text=COALESCE(excluded.body_text, messages.body_text),
                    updated_at=excluded.updated_at
                """,
                (
                    account,
                    folder,
                    int(row.get("uid") or 0),
                    row.get("uidvalidity"),
                    row.get("message_id"),
                    row.get("thread_key"),
                    row.get("subject"),
                    row.get("subject_norm"),
                    (row.get("from") or {}).get("name"),
                    (row.get("from") or {}).get("email"),
                    json.dumps(row.get("to") or [], ensure_ascii=False),
                    json.dumps(row.get("cc") or [], ensure_ascii=False),
                    row["date"].isoformat() if isinstance(row.get("date"), datetime) else row.get("date"),
                    row["internal_date"].isoformat()
                    if isinstance(row.get("internal_date"), datetime)
                    else row.get("internal_date"),
                    row.get("size"),
                    json.dumps(row.get("flags") or [], ensure_ascii=False),
                    1 if row.get("has_attachments") else 0,
                    row.get("snippet"),
                    row.get("body_text"),
                    now,
                ),
            )
            count += 1
        self.conn.commit()
        return count

    def save_body(self, account: str, folder: str, uid: int, text: str, html: str = "") -> None:
        self.conn.execute(
            "UPDATE messages SET body_text=?, snippet=?, updated_at=? WHERE account=? AND folder=? AND uid=?",
            (text, (text or "")[:280], now_utc().isoformat(), account, folder, uid),
        )
        self.conn.commit()

    def get_message(self, account: str, folder: str, uid: int) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT * FROM messages WHERE account=? AND folder=? AND uid=?",
            (account, folder, uid),
        ).fetchone()
        return dict(row) if row else None

    def search(
        self,
        query: str = "",
        *,
        account: str | None = None,
        folder: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        clauses = []
        params: list[Any] = []
        if account:
            clauses.append("account=?")
            params.append(account)
        if folder:
            clauses.append("folder=?")
            params.append(folder)
        if query:
            pattern = f"%{query}%"
            clauses.append(
                "(subject LIKE ? OR from_email LIKE ? OR from_name LIKE ? OR snippet LIKE ? OR body_text LIKE ?)"
            )
            params.extend([pattern] * 5)
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        params.append(limit)
        rows = self.conn.execute(
            f"SELECT * FROM messages {where} ORDER BY date_utc DESC LIMIT ?", params
        ).fetchall()
        return [dict(row) for row in rows]

    def thread(self, account: str, thread_key: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM messages WHERE account=? AND (thread_key=? OR message_id=?) "
            "ORDER BY date_utc ASC",
            (account, thread_key, thread_key),
        ).fetchall()
        return [dict(row) for row in rows]

    def stats(self) -> dict[str, Any]:
        total = self.conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
        accounts = self.conn.execute(
            "SELECT account, COUNT(*) AS n FROM messages GROUP BY account ORDER BY n DESC"
        ).fetchall()
        checkpoints = self.conn.execute(
            "SELECT account, folder, last_uid, last_run, last_count FROM checkpoints ORDER BY account, folder"
        ).fetchall()
        return {
            "messages": total,
            "accounts": [dict(row) for row in accounts],
            "checkpoints": [dict(row) for row in checkpoints],
        }

    # -- checkpoints -------------------------------------------------------

    def checkpoint(self, account: str, folder: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT * FROM checkpoints WHERE account=? AND folder=?", (account, folder)
        ).fetchone()
        return dict(row) if row else None

    def set_checkpoint(
        self,
        account: str,
        folder: str,
        *,
        last_uid: int,
        uidvalidity: int | None = None,
        last_count: int = 0,
    ) -> None:
        self.conn.execute(
            """
            INSERT INTO checkpoints (account, folder, uidvalidity, last_uid, last_run, last_count)
            VALUES (?,?,?,?,?,?)
            ON CONFLICT(account, folder) DO UPDATE SET
                uidvalidity=COALESCE(excluded.uidvalidity, checkpoints.uidvalidity),
                last_uid=excluded.last_uid,
                last_run=excluded.last_run,
                last_count=excluded.last_count
            """,
            (account, folder, uidvalidity, last_uid, now_utc().isoformat(), last_count),
        )
        self.conn.commit()

    def reset_checkpoint(self, account: str, folder: str) -> None:
        self.conn.execute("DELETE FROM checkpoints WHERE account=? AND folder=?", (account, folder))
        self.conn.commit()

    # -- runs --------------------------------------------------------------

    def start_run(self, account: str, folder: str, action: str) -> int:
        cursor = self.conn.execute(
            "INSERT INTO runs (account, folder, action, started_at) VALUES (?,?,?,?)",
            (account, folder, action, now_utc().isoformat()),
        )
        self.conn.commit()
        return int(cursor.lastrowid)

    def finish_run(self, run_id: int, found: int, note: str = "") -> None:
        self.conn.execute(
            "UPDATE runs SET finished_at=?, found=?, note=? WHERE id=?",
            (now_utc().isoformat(), found, note, run_id),
        )
        self.conn.commit()
