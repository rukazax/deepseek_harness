from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from mailclient.store import Store


def message(uid: int, subject: str = "Тест") -> dict:
    return {
        "uid": uid,
        "message_id": f"<{uid}@example.com>",
        "thread_key": "<root@example.com>",
        "subject": subject,
        "subject_norm": subject.lower(),
        "from": {"name": "Иван", "email": "ivan@example.com"},
        "to": [{"name": "", "email": "user@example.com"}],
        "cc": [],
        "date": datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc),
        "internal_date": datetime(2026, 12, 7, 12, 1, tzinfo=timezone.utc),
        "size": 1234,
        "flags": ["\\Seen"],
        "has_attachments": True,
        "snippet": "фрагмент",
    }


class StoreTest(unittest.TestCase):
    def test_upsert_checkpoint_search(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "test.sqlite3")
            self.assertEqual(store.upsert_messages("acc", "INBOX", [message(1, "Первый"), message(2, "Второй")]), 2)
            # Upsert is idempotent.
            store.upsert_messages("acc", "INBOX", [message(1, "Первый обновлённый")])
            self.assertEqual(store.stats()["messages"], 2)
            rows = store.search("обновлённый", account="acc")
            self.assertEqual(rows[0]["uid"], 1)

            store.set_checkpoint("acc", "INBOX", last_uid=2, uidvalidity=99, last_count=2)
            checkpoint = store.checkpoint("acc", "INBOX")
            self.assertEqual(checkpoint["last_uid"], 2)
            self.assertEqual(checkpoint["uidvalidity"], 99)

            thread = store.thread("acc", "<root@example.com>")
            self.assertEqual(len(thread), 2)
            store.close()

    def test_permissions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.sqlite3"
            Store(path).close()
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)


if __name__ == "__main__":
    unittest.main()
