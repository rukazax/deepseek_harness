"""SMTP sending and reply composition."""

from __future__ import annotations

import mimetypes
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path
from typing import Any, Iterable

from .config import Account
from .secrets import get_password


class SmtpError(RuntimeError):
    pass


def _attach(message: EmailMessage, paths: Iterable[str]) -> list[str]:
    attached: list[str] = []
    for raw_path in paths:
        path = Path(raw_path).expanduser()
        if not path.is_file():
            raise SmtpError(f"attachment not found: {path}")
        content_type, _ = mimetypes.guess_type(path.name)
        maintype, subtype = (content_type or "application/octet-stream").split("/", 1)
        data = path.read_bytes()
        message.add_attachment(data, maintype=maintype, subtype=subtype, filename=path.name)
        attached.append(path.name)
    return attached


def compose(
    account: Account,
    *,
    to: Iterable[str],
    subject: str,
    body: str,
    cc: Iterable[str] = (),
    bcc: Iterable[str] = (),
    html: str | None = None,
    attachments: Iterable[str] = (),
    in_reply_to: str | None = None,
    references: Iterable[str] = (),
    headers: dict[str, str] | None = None,
) -> tuple[EmailMessage, list[str]]:
    message = EmailMessage()
    message["From"] = account.email
    message["To"] = ", ".join(to)
    if cc:
        message["Cc"] = ", ".join(cc)
    message["Subject"] = subject
    message["Date"] = formatdate(localtime=True)
    domain = account.email.rsplit("@", 1)[-1] if "@" in account.email else None
    message["Message-ID"] = make_msgid(domain=domain)
    if in_reply_to:
        message["In-Reply-To"] = in_reply_to
    refs = [item for item in references if item]
    if refs:
        message["References"] = " ".join(refs)
    for key, value in (headers or {}).items():
        if value:
            message[key] = value
    if body:
        message.set_content(body)
    if html:
        if body:
            message.add_alternative(html, subtype="html")
        else:
            message.set_content(html, subtype="html")
    attached = _attach(message, attachments)
    return message, attached


def send(
    account: Account,
    message: EmailMessage,
    *,
    recipients: list[str],
    dry_run: bool = True,
    timeout: int = 45,
) -> dict[str, Any]:
    raw = message.as_bytes()
    result: dict[str, Any] = {
        "from": account.email,
        "to": message.get("To", ""),
        "cc": message.get("Cc", ""),
        "subject": message.get("Subject", ""),
        "message_id": message.get("Message-ID", ""),
        "bytes": len(raw),
        "recipients": recipients,
        "sent": False,
        "dry_run": dry_run,
    }
    if dry_run:
        result["preview"] = raw[:2000].decode("utf-8", errors="replace")
        return result

    password = get_password(account, timeout=timeout)
    host = str(account.smtp.get("host") or "")
    port = int(account.smtp.get("port") or 465)
    use_ssl = bool(account.smtp.get("ssl", True))
    context = ssl.create_default_context()
    try:
        if use_ssl:
            server: smtplib.SMTP = smtplib.SMTP_SSL(host, port, timeout=timeout, context=context)
        else:
            server = smtplib.SMTP(host, port, timeout=timeout)
            server.ehlo()
            if account.smtp.get("starttls", True):
                server.starttls(context=context)
                server.ehlo()
        with server:
            server.login(account.username, password)
            server.send_message(message, from_addr=account.email, to_addrs=recipients)
    except smtplib.SMTPAuthenticationError as exc:
        raise SmtpError(
            f"{account.slug}: SMTP authentication failed; check the application password and that SMTP is enabled"
        ) from exc
    except (smtplib.SMTPException, OSError) as exc:
        raise SmtpError(f"{account.slug}: SMTP error: {exc}") from exc
    result["sent"] = True
    return result


def build_reply(
    account: Account,
    original: dict[str, Any],
    *,
    body: str,
    reply_all: bool = False,
    subject: str | None = None,
    attachments: Iterable[str] = (),
) -> EmailMessage:
    sender = (original.get("from") or {}).get("email") or ""
    to = [sender] if sender else []
    cc: list[str] = []
    if reply_all:
        for address in original.get("to") or []:
            email = address.get("email")
            if email and email.lower() != account.email.lower() and email not in to:
                cc.append(email)
        for address in original.get("cc") or []:
            email = address.get("email")
            if email and email.lower() != account.email.lower() and email not in to and email not in cc:
                cc.append(email)
    references = list(original.get("_references") or [])
    message_id = original.get("message_id")
    if message_id:
        references.append(message_id)
    subject_value = subject or original.get("subject") or ""
    if subject_value and not subject_value.lower().startswith("re:"):
        subject_value = f"Re: {subject_value}"
    message, _ = compose(
        account,
        to=to,
        cc=cc,
        subject=subject_value,
        body=body,
        attachments=attachments,
        in_reply_to=message_id,
        references=references,
    )
    return message
