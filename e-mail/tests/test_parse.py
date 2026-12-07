from __future__ import annotations

import unittest

from mailclient.parse import parse_headers, parse_message

RAW = """From: =?utf-8?B?0JjQstCw0L3Qvg==?=
 =?utf-8?B?0LIg0JjQstCw0L0=?= <ivan@example.com>
To: client@example.com
Cc: second@example.com
Subject: =?utf-8?B?0J/RgNC+0LXQutGCIDTQkC4g0KDQtdC10YHRgtGAINCg0JQ=?=
Date: Mon, 07 Dec 2026 21:03:27 +0300
Message-ID: <abc123@example.com>
In-Reply-To: <prev@example.com>
References: <root@example.com> <prev@example.com>
List-Unsubscribe: <https://example.com/unsub>
Content-Type: multipart/mixed; boundary="BOUND"

--BOUND
Content-Type: text/plain; charset=utf-8
Content-Transfer-Encoding: 8bit

Добрый день.
Прошу пояснить статус.

> старое письмо

--BOUND
Content-Type: text/html; charset=utf-8

<html><body><p>Добрый день.</p><p><b>Прошу пояснить</b> статус.</p></body></html>

--BOUND
Content-Type: application/pdf; name="=?utf-8?B?0JDQutGCLnBkZg==?="
Content-Disposition: attachment; filename="=?utf-8?B?0JDQutGCLnBkZg==?="
Content-Transfer-Encoding: base64

JVBERi0xLjQK

--BOUND--
""".encode("utf-8")


class ParseTest(unittest.TestCase):
    def test_header_fields(self) -> None:
        data = parse_headers(RAW)
        self.assertEqual(data["from"]["name"], "Иванов Иван")
        self.assertEqual(data["from"]["email"], "ivan@example.com")
        self.assertEqual(data["subject"], "Проект 4А. Реестр РД")
        self.assertEqual(data["thread_key"], "<root@example.com>")
        self.assertTrue(data["is_bulk"])
        self.assertEqual(data["to"][0]["email"], "client@example.com")

    def test_message_body_and_attachment(self) -> None:
        data = parse_message(RAW, uid=42, flags=["\\Seen"], size=1000)
        self.assertEqual(data["uid"], 42)
        self.assertIn("Добрый день", data["text"])
        self.assertIn("Прошу пояснить", data["text"])
        self.assertEqual(len(data["attachments"]), 1)
        self.assertEqual(data["attachments"][0]["filename"], "Акт.pdf")
        self.assertEqual(data["attachments"][0]["content_type"], "application/pdf")
        self.assertTrue(data["has_attachments"])
        self.assertNotIn("старое письмо", data["text_clean"])

    def test_attachment_bytes(self) -> None:
        data = parse_message(RAW, uid=42)
        part = data["_attachment_data"][0]
        self.assertTrue(part["data"].startswith(b"%PDF"))


if __name__ == "__main__":
    unittest.main()
