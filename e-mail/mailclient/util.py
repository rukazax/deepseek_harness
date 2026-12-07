"""Small shared helpers: dates, sizes, headers, HTML-to-text, filenames.

No third-party dependencies: the whole client must run on a bare VPS Python.
"""

from __future__ import annotations

import base64
import html as html_module
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone
from email.header import decode_header
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Iterable

MSK = timezone(timedelta(hours=3), name="Europe/Moscow")

_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun",
           "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


# --------------------------------------------------------------------------
# time
# --------------------------------------------------------------------------

def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def now_msk() -> datetime:
    return datetime.now(MSK)


def to_msk(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(MSK)


def parse_date(value: str | None) -> datetime | None:
    """Parse an RFC 5322 date, tolerating broken headers."""
    if not value:
        return None
    try:
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError):
        return None
    if parsed is None:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def parse_since(value: str | None) -> datetime | None:
    """Parse ``7d``, ``36h``, ``2026-01-31`` or an ISO datetime."""
    if not value:
        return None
    value = value.strip()
    match = re.fullmatch(r"(\d+)\s*([dhmw])", value, re.I)
    if match:
        amount = int(match.group(1))
        unit = match.group(2).lower()
        delta = {
            "h": timedelta(hours=amount),
            "d": timedelta(days=amount),
            "w": timedelta(weeks=amount),
            "m": timedelta(minutes=amount),
        }[unit]
        return now_utc() - delta
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            return datetime.fromisoformat(value).replace(tzinfo=timezone.utc)
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except ValueError:
        raise ValueError(f"unsupported date/duration: {value!r} (use 7d, 36h, 2026-01-31)")


def imap_date(value: datetime | date) -> str:
    """RFC 3501 date: 08-Dec-2026 (locale independent)."""
    if isinstance(value, datetime):
        value = value.astimezone(MSK).date() if value.tzinfo else value.date()
    return f"{value.day:02d}-{_MONTHS[value.month - 1]}-{value.year}"


def human_date(value: datetime | None) -> str:
    value = to_msk(value)
    if value is None:
        return "—"
    if value.date() == now_msk().date():
        return value.strftime("%H:%M")
    if value.year == now_msk().year:
        return value.strftime("%d.%m %H:%M")
    return value.strftime("%d.%m.%Y %H:%M")


def iso(value: datetime | None) -> str | None:
    return to_msk(value).isoformat() if value else None


# --------------------------------------------------------------------------
# headers and text
# --------------------------------------------------------------------------

def decode_mime_header(value: str | None) -> str:
    if not value:
        return ""
    try:
        parts = decode_header(value)
    except Exception:
        return value.strip()
    out: list[str] = []
    for chunk, charset in parts:
        if isinstance(chunk, bytes):
            for enc in (charset, "utf-8", "cp1251", "koi8-r", "latin-1"):
                if not enc:
                    continue
                try:
                    out.append(chunk.decode(enc, errors="strict"))
                    break
                except (LookupError, UnicodeDecodeError):
                    continue
            else:
                out.append(chunk.decode("utf-8", errors="replace"))
        else:
            out.append(chunk)
    return "".join(out).strip()


def normalize_subject(subject: str) -> str:
    subject = decode_mime_header(subject)
    subject = re.sub(r"^\s*((re|fw|fwd|aw|sv|ответ|пересл)\s*(\[\d+\])?\s*:\s*)+", "", subject, flags=re.I)
    subject = re.sub(r"\s+", " ", subject)
    return subject.strip().lower()


def truncate(text: str, limit: int, ellipsis: str = "…") -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    if len(text) <= limit:
        return text
    return text[: max(0, limit - len(ellipsis))].rstrip() + ellipsis


def format_size(size: int | None) -> str:
    if not size:
        return "0 B"
    units = ("B", "KB", "MB", "GB")
    value = float(size)
    for unit in units:
        if value < 1024 or unit == units[-1]:
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{size} B"


def safe_filename(name: str, fallback: str = "attachment.bin") -> str:
    """Make an attachment name safe for a POSIX filesystem."""
    name = decode_mime_header(name).strip().strip("\x00")
    name = unicodedata.normalize("NFC", name)
    name = name.replace("/", "_").replace("\\", "_")
    name = re.sub(r"[\x00-\x1f\x7f]", "", name)
    name = re.sub(r"\s+", " ", name).strip(" .")
    if not name or name in {".", ".."}:
        return fallback
    if len(name) > 180:
        stem, dot, suffix = name.rpartition(".")
        if dot and len(suffix) <= 12:
            name = stem[: 170] + "." + suffix
        else:
            name = name[:180]
    return name


# --------------------------------------------------------------------------
# HTML -> text
# --------------------------------------------------------------------------

class _HTMLTextExtractor(HTMLParser):
    BLOCK = {
        "p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6",
        "blockquote", "table", "section", "article", "header", "footer", "pre",
    }
    SKIP = {"script", "style", "head", "title", "noscript", "template"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip_depth = 0
        self._link_stack: list[str | None] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        tag = tag.lower()
        if tag in self.SKIP:
            self._skip_depth += 1
            return
        if self._skip_depth:
            return
        if tag == "a":
            href = dict(attrs).get("href")
            self._link_stack.append(href)
        elif tag == "img":
            alt = dict(attrs).get("alt")
            if alt:
                self.parts.append(f"[{alt}]")
        if tag in self.BLOCK:
            self.parts.append("\n")

    def handle_startendtag(self, tag: str, attrs) -> None:
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in self.SKIP:
            self._skip_depth = max(0, self._skip_depth - 1)
            return
        if self._skip_depth:
            return
        if tag == "a" and self._link_stack:
            href = self._link_stack.pop()
            if href and href.lower().startswith(("http://", "https://", "mailto:")):
                current = "".join(self.parts[-8:])
                if href not in current:
                    self.parts.append(f" ({href})")
        if tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip_depth:
            self.parts.append(data)


def html_to_text(markup: str, limit: int = 0) -> str:
    if not markup:
        return ""
    parser = _HTMLTextExtractor()
    try:
        parser.feed(markup)
        parser.close()
    except Exception:
        text = re.sub(r"<[^>]+>", " ", markup)
        text = html_module.unescape(text)
    else:
        text = "".join(parser.parts)
    text = text.replace("\xa0", " ").replace("\u200b", "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if limit and len(text) > limit:
        text = text[:limit].rstrip() + "\n…"
    return text


def strip_quoted(text: str) -> str:
    """Drop the quoted history from a plain-text reply (best effort)."""
    lines = text.splitlines()
    cut = len(lines)
    for index, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith(">") and index > 0:
            cut = min(cut, index)
        elif re.match(r"^-{2,}\s*(original message|исходное сообщение|forwarded message)", stripped, re.I):
            cut = min(cut, index)
        elif re.match(r"^(on .+ wrote:|.*пишет:)$", stripped, re.I) and index > 0:
            cut = min(cut, index)
    result = "\n".join(lines[:cut]).strip()
    return result or text.strip()


# --------------------------------------------------------------------------
# misc
# --------------------------------------------------------------------------

def b64decode_lenient(data: str) -> bytes:
    data = re.sub(r"\s+", "", data or "")
    padding = "=" * (-len(data) % 4)
    try:
        return base64.b64decode(data + padding, validate=False)
    except Exception:
        return b""


def ensure_dir(path: Path, mode: int = 0o700) -> Path:
    path.mkdir(parents=True, exist_ok=True, mode=mode)
    try:
        path.chmod(mode)
    except OSError:
        pass
    return path


def unique_path(directory: Path, filename: str) -> Path:
    target = directory / filename
    if not target.exists():
        return target
    stem, dot, suffix = filename.rpartition(".")
    base = stem if dot else filename
    ext = f".{suffix}" if dot else ""
    counter = 2
    while True:
        candidate = directory / f"{base}-{counter}{ext}"
        if not candidate.exists():
            return candidate
        counter += 1


def split_addresses(values: Iterable[str]) -> list[str]:
    return [item for value in values for item in re.split(r",\s*", value or "") if item.strip()]
