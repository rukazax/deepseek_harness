"""Thin, defensive IMAP layer on top of :mod:`imaplib`.

Features the rest of the client relies on:

* SSL/STARTTLS, timeouts, one reconnect on a dropped connection;
* modified UTF-7 folder names (RFC 3501) and special-use flags (RFC 6154);
* UID-based search/fetch (never touches sequence numbers);
* ``BODY.PEEK`` everywhere, so reading does not mark messages as seen;
* batched header fetch and robust parsing of ``FETCH`` responses.
"""

from __future__ import annotations

import base64
import imaplib
import re
import socket
import ssl
import time
from dataclasses import dataclass, field
from datetime import datetime
from email.utils import parsedate_to_datetime
from typing import Any, Iterable

from .config import Account
from .parse import parse_flags, parse_headers
from .secrets import SecretError, get_password

HEADER_FIELDS = (
    "FROM TO CC SUBJECT DATE MESSAGE-ID IN-REPLY-TO REFERENCES "
    "LIST-UNSUBSCRIBE LIST-ID AUTO-SUBMITTED PRECEDENCE CONTENT-TYPE"
)


class ImapError(RuntimeError):
    pass


class AuthError(ImapError):
    pass


class NetworkError(ImapError):
    pass


class NotFoundError(ImapError):
    pass


# --------------------------------------------------------------------------
# modified UTF-7 (RFC 3501, section 5.1.3)
# --------------------------------------------------------------------------

def encode_mailbox(name: str) -> str:
    if not name:
        return '""'
    out: list[str] = []
    buffer: list[str] = []

    def flush() -> None:
        if not buffer:
            return
        encoded = base64.b64encode("".join(buffer).encode("utf-16-be")).decode("ascii")
        out.append("&" + encoded.rstrip("=").replace("/", ",") + "-")
        buffer.clear()

    for char in name:
        code = ord(char)
        if char == "&":
            flush()
            out.append("&-")
        elif 0x20 <= code <= 0x7E:
            flush()
            out.append(char)
        else:
            buffer.append(char)
    flush()
    return "".join(out)


def decode_mailbox(name: str) -> str:
    result: list[str] = []
    index = 0
    while index < len(name):
        char = name[index]
        if char != "&":
            result.append(char)
            index += 1
            continue
        end = name.find("-", index)
        if end == -1:
            result.append(name[index:])
            break
        token = name[index + 1 : end]
        if not token:
            result.append("&")
        else:
            payload = token.replace(",", "/")
            payload += "=" * (-len(payload) % 4)
            try:
                result.append(base64.b64decode(payload).decode("utf-16-be"))
            except Exception:
                result.append(name[index : end + 1])
        index = end + 1
    return "".join(result)


def _quote(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _quote_bytes(value: str) -> bytes:
    return _quote(value).encode("utf-8")


def _wire_folder(name: str) -> str:
    """Quote a mailbox name and encode it as modified UTF-7 for the wire."""
    return _quote(encode_mailbox(name))


def _criteria_bytes(criteria: Iterable[str | bytes]) -> list[bytes]:
    result: list[bytes] = []
    for item in criteria:
        if isinstance(item, bytes):
            result.append(item)
        else:
            result.append(str(item).encode("utf-8"))
    return result


@dataclass
class Folder:
    name: str
    delimiter: str | None = None
    flags: list[str] = field(default_factory=list)
    raw_name: str = ""

    @property
    def role(self) -> str | None:
        lowered = {flag.lower() for flag in self.flags}
        mapping = {
            "\\inbox": "inbox",
            "\\sent": "sent",
            "\\drafts": "drafts",
            "\\trash": "trash",
            "\\junk": "junk",
            "\\archive": "archive",
            "\\flagged": "flagged",
            "\\all": "archive",
        }
        for flag, role in mapping.items():
            if flag in lowered:
                return role
        name = self.name.lower()
        aliases = {
            "inbox": "inbox",
            "sent": "sent",
            "sent mail": "sent",
            "sent items": "sent",
            "отправленные": "sent",
            "drafts": "drafts",
            "черновики": "drafts",
            "trash": "trash",
            "deleted": "trash",
            "deleted items": "trash",
            "удалённые": "trash",
            "удаленные": "trash",
            "корзина": "trash",
            "junk": "junk",
            "spam": "junk",
            "спам": "junk",
            "archive": "archive",
            "архив": "archive",
            "all mail": "archive",
        }
        for alias, role in aliases.items():
            if name == alias or name.endswith("/" + alias):
                return role
        return None


class ImapClient:
    def __init__(self, account: Account, *, timeout: int | None = None, debug: bool = False):
        self.account = account
        self.timeout = int(timeout or account.options.get("timeout") or 45)
        self.debug = debug or bool(account.options.get("imap_debug"))
        self.conn: imaplib.IMAP4 | None = None
        self.selected: str | None = None
        self._password: str | None = None
        self._folders: list[Folder] | None = None

    # -- lifecycle ---------------------------------------------------------

    def __enter__(self) -> "ImapClient":
        self.connect()
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()

    def connect(self) -> None:
        if self.conn is not None:
            return
        try:
            self._password = get_password(self.account, timeout=self.timeout)
        except SecretError:
            raise
        context = ssl.create_default_context()
        host = self.account.host
        port = int(self.account.imap.get("port") or 993)
        try:
            # Yandex resets an occasional TLS handshake under load; one short
            # retry is cheaper than failing a whole digest.
            for attempt in range(3):
                try:
                    if self.account.imap.get("ssl", True):
                        self.conn = imaplib.IMAP4_SSL(
                            host, port, ssl_context=context, timeout=self.timeout
                        )
                    else:
                        self.conn = imaplib.IMAP4(host, port, timeout=self.timeout)
                        if self.account.imap.get("starttls"):
                            self.conn.starttls(ssl_context=context)
                    break
                except (ssl.SSLError, OSError, imaplib.IMAP4.abort) as exc:
                    self.conn = None
                    if attempt >= 2:
                        if isinstance(exc, imaplib.IMAP4.abort):
                            raise NetworkError(
                                f"{self.account.slug}: server dropped the IMAP connection during greeting"
                            ) from exc
                        raise
                    time.sleep(2.0 * (attempt + 1))
            if self.debug:
                self.conn.debug = 4
            try:
                self.conn.login(self.account.username, self._password)
            except imaplib.IMAP4.error as exc:
                self.conn.shutdown()
                self.conn = None
                raise self._login_error(exc) from exc
        except (socket.timeout, TimeoutError) as exc:
            self.conn = None
            raise NetworkError(f"{self.account.slug}: IMAP connection timed out") from exc
        except (ssl.SSLError, OSError) as exc:
            self.conn = None
            raise NetworkError(f"{self.account.slug}: cannot connect to {host}:{port}: {exc}") from exc

    def _login_error(self, exc: Exception) -> ImapError:
        text = str(exc)
        lowered = text.lower()
        if "application-specific password" in lowered or "parol prilozheniya" in lowered or "прилож" in lowered:
            return AuthError(
                f"{self.account.slug}: provider requires an application password for IMAP. "
                f"Create one in the account security settings and store it in KeePass, then run "
                f"`mailctl accounts set-secret {self.account.slug} --stdin`."
            )
        if "authenticationfailed" in lowered or "invalid credentials" in lowered or "login invalid" in lowered:
            return AuthError(
                f"{self.account.slug}: IMAP authentication failed. Check the login, the application "
                f"password in KeePass and that IMAP access is enabled in the account settings."
            )
        return ImapError(f"{self.account.slug}: IMAP login failed: {text.splitlines()[0] if text else exc}")

    def close(self) -> None:
        if self.conn is None:
            return
        try:
            if self.selected:
                try:
                    self.conn.close()
                except Exception:
                    pass
            try:
                self.conn.logout()
            except Exception:
                pass
        finally:
            self.conn = None
            self.selected = None

    def _reconnect(self) -> None:
        self.close()
        self._folders = None
        self.connect()

    def _run(self, operation, *args, retries: int = 1, **kwargs):
        """Run an IMAP operation, reconnecting once on a dropped connection."""
        if self.conn is None:
            self.connect()
        attempt = 0
        while True:
            try:
                return operation(*args, **kwargs)
            except (imaplib.IMAP4.abort, imaplib.IMAP4.error) as exc:
                text = str(exc)
                if isinstance(exc, imaplib.IMAP4.abort) or "socket error" in text.lower() or "eof" in text.lower():
                    if attempt < retries:
                        attempt += 1
                        time.sleep(1.0)
                        self._reconnect()
                        continue
                    raise NetworkError(f"{self.account.slug}: IMAP connection lost: {text}") from exc
                raise ImapError(f"{self.account.slug}: {text}") from exc
            except (socket.timeout, TimeoutError, OSError) as exc:
                if attempt < retries:
                    attempt += 1
                    time.sleep(1.0)
                    self._reconnect()
                    continue
                raise NetworkError(f"{self.account.slug}: IMAP network error: {exc}") from exc

    # -- folders -----------------------------------------------------------

    def list_folders(self, refresh: bool = False) -> list[Folder]:
        if self._folders is not None and not refresh:
            return self._folders
        typ, data = self._run(lambda: self.conn.list())
        if typ != "OK":
            raise ImapError(f"{self.account.slug}: LIST failed: {data!r}")
        folders: list[Folder] = []
        for item in data or []:
            if not item:
                continue
            if isinstance(item, tuple):
                item = item[0]
            folder = self._parse_list_item(item)
            if folder:
                folders.append(folder)
        if not any(f.name.upper() == "INBOX" for f in folders):
            folders.insert(0, Folder(name="INBOX", delimiter="/", flags=["\\Inbox"]))
        self._folders = folders
        return folders

    @staticmethod
    def _parse_list_item(raw: bytes) -> Folder | None:
        try:
            text = raw.decode("utf-8", errors="replace")
        except Exception:
            return None
        match = re.match(r'^\((?P<flags>[^)]*)\)\s+(?P<delim>"(?:[^"\\]|\\.)*"|NIL)\s+(?P<name>.*)$', text, re.S)
        if not match:
            return None
        flags = [flag for flag in match.group("flags").split() if flag]
        delim_raw = match.group("delim")
        delimiter = None if delim_raw == "NIL" else delim_raw[1:-1].replace('\\"', '"')
        name_raw = match.group("name").strip()
        if name_raw.startswith('"') and name_raw.endswith('"'):
            name_raw = name_raw[1:-1].replace('\\"', '"').replace("\\\\", "\\")
        elif name_raw.startswith("{") and name_raw.endswith("}"):
            return None
        name = decode_mailbox(name_raw)
        return Folder(name=name, delimiter=delimiter, flags=flags, raw_name=name_raw)

    def find_folder(self, name_or_role: str) -> Folder:
        needle = name_or_role.strip()
        folders = self.list_folders()
        for folder in folders:
            if folder.name.lower() == needle.lower():
                return folder
        for folder in folders:
            if folder.role == needle.lower():
                return folder
        for folder in folders:
            if needle.lower() in folder.name.lower():
                return folder
        raise NotFoundError(
            f"{self.account.slug}: folder {name_or_role!r} not found; "
            f"available: {', '.join(f.name for f in folders[:15])}"
        )

    def folder_name(self, name_or_role: str) -> str:
        return self.find_folder(name_or_role).name

    # -- select/status -----------------------------------------------------

    def select(self, folder: str = "INBOX", readonly: bool = True) -> dict[str, Any]:
        name = self.folder_name(folder) if folder.upper() != "INBOX" else "INBOX"
        quoted = _wire_folder(name)
        typ, data = self._run(lambda: self.conn.select(quoted, readonly=readonly))
        if typ != "OK":
            raise ImapError(f"{self.account.slug}: cannot select {name}: {data!r}")
        self.selected = name
        count = 0
        try:
            count = int((data or [b"0"])[0] or 0)
        except (TypeError, ValueError):
            pass
        uidvalidity = None
        uidnext = None
        try:
            typ, value = self.conn.response("UIDVALIDITY")
            if typ == "UIDVALIDITY" and value and value[0]:
                uidvalidity = int(value[0])
        except Exception:
            pass
        try:
            typ, value = self.conn.response("UIDNEXT")
            if typ == "UIDNEXT" and value and value[0]:
                uidnext = int(value[0])
        except Exception:
            pass
        return {
            "folder": name,
            "messages": count,
            "uidvalidity": uidvalidity,
            "uidnext": uidnext,
            "readonly": readonly,
        }

    def status(self, folder: str) -> dict[str, int | None]:
        name = self.folder_name(folder) if folder.upper() != "INBOX" else "INBOX"
        typ, data = self._run(lambda: self.conn.status(_wire_folder(name), "(MESSAGES UNSEEN UIDNEXT UIDVALIDITY)"))
        if typ != "OK":
            raise ImapError(f"{self.account.slug}: STATUS {name} failed: {data!r}")
        text = b" ".join(item for item in (data or []) if isinstance(item, bytes)).decode("utf-8", errors="replace")
        result: dict[str, int | None] = {"messages": None, "unseen": None, "uidnext": None, "uidvalidity": None}
        for key, pattern in (
            ("messages", r"MESSAGES\s+(\d+)"),
            ("unseen", r"UNSEEN\s+(\d+)"),
            ("uidnext", r"UIDNEXT\s+(\d+)"),
            ("uidvalidity", r"UIDVALIDITY\s+(\d+)"),
        ):
            match = re.search(pattern, text)
            result[key] = int(match.group(1)) if match else None
        return result

    # -- search ------------------------------------------------------------

    def search(self, criteria: Iterable[str | bytes], charset: str | None = None) -> list[int]:
        if self.selected is None:
            self.select("INBOX", readonly=True)
        args: list[Any] = []
        if charset:
            args.extend(["CHARSET", charset])
        args.extend(_criteria_bytes(criteria))
        typ, data = self._run(lambda: self.conn.uid("SEARCH", *args))
        if typ != "OK":
            raise ImapError(f"{self.account.slug}: SEARCH failed: {data!r}")
        uids: list[int] = []
        for chunk in data or []:
            if not chunk:
                continue
            for token in chunk.split():
                try:
                    uids.append(int(token))
                except ValueError:
                    continue
        return sorted(set(uids))

    # -- fetch -------------------------------------------------------------

    def fetch_headers(self, uids: Iterable[int], batch: int = 80) -> list[dict[str, Any]]:
        if self.selected is None:
            self.select("INBOX", readonly=True)
        result: list[dict[str, Any]] = []
        uid_list = [int(uid) for uid in uids]
        for start in range(0, len(uid_list), batch):
            chunk = uid_list[start : start + batch]
            query = (
                f"(UID FLAGS INTERNALDATE RFC822.SIZE BODYSTRUCTURE "
                f"BODY.PEEK[HEADER.FIELDS ({HEADER_FIELDS})])"
            )
            typ, data = self._run(
                lambda chunk=chunk, query=query: self.conn.uid(
                    "FETCH", ",".join(str(uid) for uid in chunk), query
                )
            )
            if typ != "OK":
                raise ImapError(f"{self.account.slug}: FETCH headers failed: {data!r}")
            for item in self._parse_fetch(data):
                raw = item.get("body") or b""
                if not raw:
                    continue
                uid = item.get("uid")
                internal = item.get("internal_date")
                size = item.get("size")
                flags = item.get("flags") or []
                parsed = parse_headers(
                    raw, uid=uid, flags=flags, internal_date=internal, size=size
                )
                structure = item.get("meta") or b""
                if re.search(rb'(?i)("ATTACHMENT"|filename)', structure):
                    parsed["has_attachments"] = True
                result.append(parsed)
        order = {uid: index for index, uid in enumerate(uid_list)}
        result.sort(key=lambda row: order.get(row.get("uid"), 10**9))
        return result

    def fetch_message(self, uid: int) -> dict[str, Any]:
        if self.selected is None:
            self.select("INBOX", readonly=True)
        typ, data = self._run(
            lambda: self.conn.uid("FETCH", str(uid), "(UID FLAGS INTERNALDATE RFC822.SIZE BODY.PEEK[])")
        )
        if typ != "OK":
            raise ImapError(f"{self.account.slug}: FETCH {uid} failed: {data!r}")
        items = self._parse_fetch(data)
        if not items:
            raise NotFoundError(f"{self.account.slug}: message UID {uid} not found in {self.selected}")
        item = items[0]
        raw = item.get("body")
        if not raw:
            raise NotFoundError(f"{self.account.slug}: message UID {uid} has no body")
        return {
            "raw": raw,
            "uid": item.get("uid") or uid,
            "flags": item.get("flags") or [],
            "internal_date": item.get("internal_date"),
            "size": item.get("size"),
        }

    @staticmethod
    def _parse_fetch(data: list[Any]) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for entry in data or []:
            if not isinstance(entry, tuple) or len(entry) < 2:
                continue
            meta, raw = entry[0], entry[1]
            if not isinstance(meta, bytes):
                continue
            uid_match = re.search(rb"\bUID\s+(\d+)", meta)
            if not uid_match:
                continue
            flags_match = re.search(rb"\bFLAGS\s+\(([^)]*)\)", meta)
            size_match = re.search(rb"\bRFC822\.SIZE\s+(\d+)", meta)
            date_match = re.search(rb'\bINTERNALDATE\s+"([^"]+)"', meta)
            internal = None
            if date_match:
                try:
                    internal = parsedate_to_datetime(date_match.group(1).decode("ascii", errors="replace"))
                except Exception:
                    internal = None
            items.append(
                {
                    "uid": int(uid_match.group(1)),
                    "flags": parse_flags(flags_match.group(1) if flags_match else None),
                    "size": int(size_match.group(1)) if size_match else None,
                    "internal_date": internal,
                    "meta": meta,
                    "body": raw if isinstance(raw, bytes) else bytes(raw),
                }
            )
        return items

    # -- mutations ---------------------------------------------------------

    def set_flags(
        self,
        uids: Iterable[int],
        add: Iterable[str] = (),
        remove: Iterable[str] = (),
    ) -> None:
        uid_set = ",".join(str(int(uid)) for uid in uids)
        add_list = [str(flag) for flag in add]
        remove_list = [str(flag) for flag in remove]
        if add_list:
            typ, data = self._run(
                lambda: self.conn.uid("STORE", uid_set, "+FLAGS.SILENT", "(" + " ".join(add_list) + ")")
            )
            if typ != "OK":
                raise ImapError(f"{self.account.slug}: cannot add flags {add_list}: {data!r}")
        if remove_list:
            typ, data = self._run(
                lambda: self.conn.uid("STORE", uid_set, "-FLAGS.SILENT", "(" + " ".join(remove_list) + ")")
            )
            if typ != "OK":
                raise ImapError(f"{self.account.slug}: cannot remove flags {remove_list}: {data!r}")

    def move(self, uids: Iterable[int], destination: str) -> None:
        uid_set = ",".join(str(int(uid)) for uid in uids)
        dest = self.folder_name(destination)
        capabilities = {item.upper() for item in (self.conn.capabilities or ())}
        if "MOVE" in capabilities:
            typ, data = self._run(lambda: self.conn.uid("MOVE", uid_set, _wire_folder(dest)))
            if typ != "OK":
                raise ImapError(f"{self.account.slug}: MOVE to {dest} failed: {data!r}")
            return
        typ, data = self._run(lambda: self.conn.uid("COPY", uid_set, _wire_folder(dest)))
        if typ != "OK":
            raise ImapError(f"{self.account.slug}: COPY to {dest} failed: {data!r}")
        self.set_flags(uids, add=["\\Deleted"])
        self.expunge()

    def copy(self, uids: Iterable[int], destination: str) -> None:
        uid_set = ",".join(str(int(uid)) for uid in uids)
        dest = self.folder_name(destination)
        typ, data = self._run(lambda: self.conn.uid("COPY", uid_set, _wire_folder(dest)))
        if typ != "OK":
            raise ImapError(f"{self.account.slug}: COPY to {dest} failed: {data!r}")

    def expunge(self) -> None:
        typ, data = self._run(lambda: self.conn.expunge())
        if typ != "OK":
            raise ImapError(f"{self.account.slug}: EXPUNGE failed: {data!r}")

    def append(self, folder: str, raw: bytes, flags: str = "(\\Seen)") -> None:
        name = self.folder_name(folder) if folder.upper() != "INBOX" else "INBOX"
        typ, data = self._run(
            lambda: self.conn.append(_wire_folder(name), flags, imaplib.Time2Internaldate(time.time()), raw)
        )
        if typ != "OK":
            raise ImapError(f"{self.account.slug}: APPEND to {name} failed: {data!r}")

    def capabilities(self) -> list[str]:
        if self.conn is None:
            self.connect()
        return list(self.conn.capabilities or ())

    # -- high-level helpers ------------------------------------------------

    def folder_map(self) -> dict[str, str]:
        mapping: dict[str, str] = {}
        for folder in self.list_folders():
            role = folder.role
            if role and role not in mapping:
                mapping[role] = folder.name
        mapping.setdefault("inbox", "INBOX")
        return mapping

    def recent(self, folder: str = "INBOX", limit: int = 20, since: datetime | None = None) -> list[dict[str, Any]]:
        self.select(folder, readonly=True)
        criteria: list[str] = []
        if since:
            from .util import imap_date

            criteria = ["SINCE", imap_date(since)]
        uids = self.search(criteria or ["ALL"])
        selected = uids[-limit:] if limit else uids
        return self.fetch_headers(list(reversed(selected)))
