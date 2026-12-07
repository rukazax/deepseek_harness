"""MIME parsing: headers, bodies, attachments, threads."""

from __future__ import annotations

import email
import email.policy
import re
from datetime import datetime
from email.message import Message
from email.utils import getaddresses
from typing import Any

from .util import (
    b64decode_lenient,
    decode_mime_header,
    html_to_text,
    normalize_subject,
    parse_date,
    safe_filename,
    strip_quoted,
    truncate,
)


def _raw_header(msg: Message, field: str) -> str:
    """Return the raw (still encoded) value of the first matching header."""
    wanted = field.lower()
    for name, value in msg.raw_items():
        if name.lower() == wanted:
            return value
    return ""


def _unfold(value: str) -> str:
    return re.sub(r"\r?\n[ \t]+", " ", value or "")


def _addresses(msg: Message, field: str) -> list[dict[str, str]]:
    values = [
        _unfold(value)
        for name, value in msg.raw_items()
        if name.lower() == field.lower()
    ]
    result: list[dict[str, str]] = []
    for name, address in getaddresses(values):
        name = decode_mime_header(name)
        address = (address or "").strip()
        if address or name:
            result.append({"name": name, "email": address})
    return result


def _ids(value: str | None) -> list[str]:
    if not value:
        return []
    return re.findall(r"<[^<>]+>", value)


def _flag_list(raw: bytes | str | None) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, bytes):
        raw = raw.decode("ascii", errors="replace")
    return [item for item in raw.split() if item]


def _part_filename(part: Message) -> str:
    filename = part.get_filename()
    if filename:
        return decode_mime_header(filename)
    name = part.get_param("name", header="content-type")
    if name:
        return decode_mime_header(name)
    return ""


def _part_is_attachment(part: Message) -> bool:
    if part.is_multipart():
        return False
    disposition = (part.get_content_disposition() or "").lower()
    if disposition == "attachment":
        return True
    if part.get_filename() or part.get_param("name", header="content-type"):
        return True
    return False


def _decode_payload(part: Message) -> bytes:
    try:
        payload = part.get_payload(decode=True)
        if payload is not None:
            return payload
    except Exception:
        pass
    raw = part.get_payload()
    if isinstance(raw, str):
        return raw.encode("utf-8", errors="replace")
    return b""


def attachments(msg: Message) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for index, part in enumerate(msg.walk()):
        if not _part_is_attachment(part):
            continue
        data = _decode_payload(part)
        filename = _part_filename(part) or f"part-{index}.bin"
        result.append(
            {
                "index": index,
                "filename": safe_filename(filename, fallback=f"part-{index}.bin"),
                "content_type": part.get_content_type(),
                "size": len(data),
                "content_id": (part.get("Content-ID") or "").strip("<>") or None,
                "inline": (part.get_content_disposition() or "").lower() == "inline",
                "data": data,
            }
        )
    return result


def _text_from_part(part: Message) -> str:
    try:
        content = part.get_content()
        if isinstance(content, str):
            return content
    except Exception:
        pass
    payload = _decode_payload(part)
    charset = part.get_content_charset() or "utf-8"
    for encoding in (charset, "utf-8", "cp1251", "koi8-r", "latin-1"):
        try:
            return payload.decode(encoding)
        except (LookupError, UnicodeDecodeError):
            continue
    return payload.decode("utf-8", errors="replace")


def body_parts(msg: Message) -> dict[str, str]:
    """Return {'text': ..., 'html': ...} with both alternatives if present."""
    text = ""
    markup = ""
    try:
        plain_part = msg.get_body(preferencelist=("plain",))
        if plain_part is not None:
            text = _text_from_part(plain_part)
    except Exception:
        text = ""
    try:
        html_part = msg.get_body(preferencelist=("html",))
        if html_part is not None:
            markup = _text_from_part(html_part)
    except Exception:
        markup = ""
    if not text and markup:
        text = html_to_text(markup)
    if not text:
        # Last resort: a flat non-multipart message.
        if not msg.is_multipart():
            text = _text_from_part(msg)
    return {"text": text, "html": markup}


def header_dict(
    msg: Message,
    *,
    uid: int | None = None,
    flags: list[str] | None = None,
    internal_date: datetime | None = None,
    size: int | None = None,
) -> dict[str, Any]:
    subject = decode_mime_header(_raw_header(msg, "Subject"))
    from_list = _addresses(msg, "From")
    sender = from_list[0] if from_list else {"name": "", "email": ""}
    message_id = (msg.get("Message-ID") or "").strip()
    references = _ids(msg.get("References"))
    in_reply_to = _ids(msg.get("In-Reply-To"))
    date = parse_date(_raw_header(msg, "Date")) or internal_date
    list_unsubscribe = _raw_header(msg, "List-Unsubscribe")
    auto_submitted = _raw_header(msg, "Auto-Submitted").lower()
    precedence = _raw_header(msg, "Precedence").lower()
    return {
        "uid": uid,
        "message_id": message_id or None,
        "thread_key": references[0] if references else (message_id or None),
        "in_reply_to": in_reply_to[-1] if in_reply_to else None,
        "subject": subject,
        "subject_norm": normalize_subject(subject),
        "from": sender,
        "from_all": from_list,
        "to": _addresses(msg, "To"),
        "cc": _addresses(msg, "Cc"),
        "reply_to": _addresses(msg, "Reply-To"),
        "date": date,
        "internal_date": internal_date,
        "size": size,
        "flags": flags or [],
        "unread": "\\Seen" not in (flags or []),
        "flagged": "\\Flagged" in (flags or []),
        "answered": "\\Answered" in (flags or []),
        "has_attachments": msg.get_content_maintype() == "multipart"
        and any(_part_is_attachment(p) for p in msg.walk()),
        "list_unsubscribe": bool(list_unsubscribe),
        "list_id": _raw_header(msg, "List-Id").strip() or None,
        "auto_submitted": auto_submitted or None,
        "precedence": precedence or None,
        "is_bulk": bool(list_unsubscribe) or auto_submitted not in ("", "no") or precedence in ("bulk", "list", "junk"),
        "content_type": msg.get_content_type(),
    }


def parse_headers(
    raw: bytes,
    *,
    uid: int | None = None,
    flags: list[str] | None = None,
    internal_date: datetime | None = None,
    size: int | None = None,
) -> dict[str, Any]:
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    return header_dict(msg, uid=uid, flags=flags, internal_date=internal_date, size=size)


def parse_message(raw: bytes, **kwargs: Any) -> dict[str, Any]:
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    data = header_dict(msg, **kwargs)
    bodies = body_parts(msg)
    data["text"] = bodies["text"]
    data["html"] = bodies["html"]
    data["text_clean"] = strip_quoted(bodies["text"]) if bodies["text"] else ""
    data["snippet"] = truncate(re.sub(r"\s+", " ", bodies["text"]), 280)
    parts = attachments(msg)
    data["attachments"] = [
        {key: value for key, value in part.items() if key != "data"} for part in parts
    ]
    data["_attachment_data"] = parts
    data["has_attachments"] = bool(parts)
    return data


def parse_flags(raw: bytes | str | None) -> list[str]:
    return _flag_list(raw)
