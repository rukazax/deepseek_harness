from __future__ import annotations

import unittest

from mailclient.cli import _rule_matches


MESSAGE = {
    "subject": "RE: Проект 4А. Реестр РД",
    "from": {"name": "Иван", "email": "ivan@example.com"},
    "to": [{"email": "user@example.com"}],
    "has_attachments": True,
}


class RuleTest(unittest.TestCase):
    def test_from_and_subject(self) -> None:
        rule = {"match": {"from": r"@example\.com$", "subject": "реестр"}}
        self.assertTrue(_rule_matches(rule, MESSAGE))

    def test_attachment_boolean(self) -> None:
        self.assertTrue(_rule_matches({"match": {"has_attachments": True}}, MESSAGE))
        self.assertFalse(_rule_matches({"match": {"has_attachments": False}}, MESSAGE))

    def test_no_match(self) -> None:
        self.assertFalse(_rule_matches({"match": {"from": "other@"}}, MESSAGE))

    def test_empty_match_matches_all(self) -> None:
        self.assertTrue(_rule_matches({}, MESSAGE))


if __name__ == "__main__":
    unittest.main()
