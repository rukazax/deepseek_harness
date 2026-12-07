from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from mailclient.config import Account, Paths, get_mailbox, load_registry
from mailclient.profiles import create_mailbox


class AccountTest(unittest.TestCase):
    def test_provider_defaults(self) -> None:
        account = Account(slug="x", email="user@yandex.ru")
        self.assertEqual(account.provider, "yandex")
        self.assertEqual(account.imap["host"], "imap.yandex.ru")
        self.assertEqual(account.smtp["host"], "smtp.yandex.ru")
        self.assertEqual(account.secret["entry"], "IMAP — user@yandex.ru")

    def test_explicit_generic_host(self) -> None:
        account = Account(
            slug="x",
            email="user@corp.example",
            provider="generic",
            imap={"host": "mail.example", "port": 143, "ssl": False},
        )
        self.assertEqual(account.host, "mail.example")
        self.assertFalse(account.imap["ssl"])

    def test_registry_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            paths = Paths.discover(tmp)
            account = Account(slug="a", email="user@example.com", provider="gmail")
            registry = load_registry(paths)
            registry.accounts["a"] = account
            registry.save()
            loaded = load_registry(paths)
            self.assertEqual(loaded.get("a").email, "user@example.com")
            self.assertEqual(loaded.get("USER@EXAMPLE.COM").slug, "a")
            self.assertEqual(paths.accounts_file.stat().st_mode & 0o777, 0o600)


class MailboxTest(unittest.TestCase):
    def test_create_and_load(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            paths = Paths.discover(tmp)
            path = create_mailbox(
                paths,
                slug="demo",
                account="demo-account",
                title="Демо",
                folders=["INBOX", "Sent"],
                purpose="Проверка",
            )
            mailbox = get_mailbox(paths, "demo")
            self.assertEqual(mailbox.account, "demo-account")
            self.assertEqual(mailbox.folders, ["INBOX", "Sent"])
            self.assertTrue((path / "PROMPT.md").exists())
            self.assertTrue((path / "AGENTS.md").exists())
            self.assertIn("--mailbox demo", (path / "AGENTS.md").read_text(encoding="utf-8"))

    def test_duplicate_without_force(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            paths = Paths.discover(tmp)
            create_mailbox(paths, slug="demo", account="a")
            with self.assertRaises(FileExistsError):
                create_mailbox(paths, slug="demo", account="a")


if __name__ == "__main__":
    unittest.main()
