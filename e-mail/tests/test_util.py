from __future__ import annotations

import unittest
from datetime import datetime, timezone

from mailclient.imap import decode_mailbox, encode_mailbox
from mailclient.util import (
    decode_mime_header,
    html_to_text,
    imap_date,
    normalize_subject,
    parse_since,
    safe_filename,
    strip_quoted,
)


class MailboxEncodingTest(unittest.TestCase):
    def test_ascii(self) -> None:
        self.assertEqual(encode_mailbox("INBOX"), "INBOX")
        self.assertEqual(encode_mailbox("Sent"), "Sent")

    def test_cyrillic_roundtrip(self) -> None:
        for name in ("Отправленные", "Черновики", "Корзина", "Спам", "Архив"):
            encoded = encode_mailbox(name)
            self.assertNotIn("Отправленные", encoded)
            self.assertEqual(decode_mailbox(encoded), name)

    def test_ampersand_and_pipe(self) -> None:
        for name in ("A&B", "Drafts|template", "a b/c"):
            self.assertEqual(decode_mailbox(encode_mailbox(name)), name)

    def test_known_encoding(self) -> None:
        self.assertEqual(encode_mailbox("Отправленные"), "&BB4EQgQ,BEAEMAQyBDsENQQ9BD0ESwQ1-")


class DatesTest(unittest.TestCase):
    def test_imap_date_is_locale_independent(self) -> None:
        self.assertEqual(imap_date(datetime(2026, 12, 8, tzinfo=timezone.utc)), "08-Dec-2026")

    def test_parse_since_days(self) -> None:
        value = parse_since("7d")
        self.assertIsNotNone(value)
        self.assertGreater(value.tzinfo.utcoffset(value).total_seconds(), -100000)

    def test_parse_since_date(self) -> None:
        self.assertEqual(parse_since("2026-01-31").year, 2026)

    def test_parse_since_bad(self) -> None:
        with self.assertRaises(ValueError):
            parse_since("soon")


class HeadersTest(unittest.TestCase):
    def test_folded_encoded_words(self) -> None:
        raw = (
            "=?utf-8?B?0KHQu9C10YHQsNGA0YfRg9C6INCQ0L3QtNGA0LXQuSDQktGP0YfQtdGB0Ls=?=\r\n"
            " =?utf-8?B?0LDQstC+0LLQuNGH?="
        )
        self.assertEqual(decode_mime_header(raw), "Слесарчук Андрей Вячеславович")

    def test_normalize_subject(self) -> None:
        self.assertEqual(normalize_subject("RE: Fwd: Символ 4А"), "символ 4а")
        self.assertEqual(normalize_subject("Ответ:   Проект"), "проект")

    def test_strip_quoted(self) -> None:
        text = "Новый ответ\n\n> старое письмо\n> ещё"
        self.assertEqual(strip_quoted(text), "Новый ответ")


class HtmlTest(unittest.TestCase):
    def test_links_and_blocks(self) -> None:
        markup = "<p>Привет, <b>мир</b>!</p><a href='https://example.com'>ссылка</a>"
        text = html_to_text(markup)
        self.assertIn("Привет, мир!", text)
        self.assertIn("https://example.com", text)

    def test_scripts_removed(self) -> None:
        self.assertNotIn("alert", html_to_text("<script>alert(1)</script><p>ok</p>"))

    def test_entities(self) -> None:
        self.assertIn("«ёлка»", html_to_text("&laquo;ёлка&raquo;"))


class FilenamesTest(unittest.TestCase):
    def test_traversal(self) -> None:
        value = safe_filename("../../etc/passwd")
        self.assertNotIn("/", value)
        self.assertFalse(value.startswith(".."))

    def test_empty(self) -> None:
        self.assertEqual(safe_filename("  .  "), "attachment.bin")

    def test_cyrillic_kept(self) -> None:
        self.assertEqual(safe_filename("Акт проверки.pdf"), "Акт проверки.pdf")


if __name__ == "__main__":
    unittest.main()
