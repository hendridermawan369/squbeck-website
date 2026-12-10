"""Transactional email through an outbox table.

Callers ``enqueue`` inside their own transaction, so an email exists only if the event that caused it was committed.
``deliver_due`` sends queued messages (after the response via BackgroundTasks, and again from the cron tick), with
exponential backoff and at most MAX_ATTEMPTS tries. Providers: console (development), SMTP (stdlib), Resend (HTTPS API).
"""
from __future__ import annotations

import base64
import json
import logging
import re
import smtplib
import ssl
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .models import EmailOutbox

log = logging.getLogger("squbeck.mail")
MAX_ATTEMPTS = 5
MAX_ATTACHMENT_BYTES = 4 * 1024 * 1024
EMAIL_RE = re.compile(r"^[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+$")


class MailError(RuntimeError):
    pass


def valid_address(a: str) -> bool:
    return bool(EMAIL_RE.match(a or "")) and len(a) <= 254


def enqueue(db: Session, *, to: list[str], subject: str, body: str, kind: str, organization_id: int | None = None,
            attachments: list[tuple[str, str, bytes]] | None = None) -> EmailOutbox | None:
    to = sorted({a.strip().lower() for a in to if valid_address(a.strip())})
    if not to:
        return None
    files, total = [], 0
    for name, ctype, data in attachments or []:
        total += len(data)
        if total > MAX_ATTACHMENT_BYTES:
            body += f"\n\n(Attachment {name} was left out because the message would exceed 4 MB. Download it from the admin area.)"
            continue
        files.append({"filename": name, "content_type": ctype, "b64": base64.b64encode(data).decode()})
    msg = EmailOutbox(to=to, subject=subject[:200], body=body, attachments=files, kind=kind, organization_id=organization_id)
    db.add(msg)
    return msg


def _mime(m: EmailOutbox) -> EmailMessage:
    e = EmailMessage()
    e["From"], e["To"], e["Subject"] = settings.email_from, ", ".join(m.to), m.subject
    e.set_content(m.body)
    for a in m.attachments:
        maintype, subtype = a["content_type"].split("/", 1)
        e.add_attachment(base64.b64decode(a["b64"]), maintype=maintype, subtype=subtype, filename=a["filename"])
    return e


def _send_smtp(m: EmailOutbox) -> None:
    if not settings.smtp_host:
        raise MailError("SMTP_HOST is not set.")
    ctx = ssl.create_default_context()
    if settings.smtp_port == 465:
        server = smtplib.SMTP_SSL(settings.smtp_host, 465, timeout=15, context=ctx)
    else:
        server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15)
        server.starttls(context=ctx)
    with server:
        if settings.smtp_user:
            server.login(settings.smtp_user, settings.smtp_password or "")
        server.send_message(_mime(m))


def _send_resend(m: EmailOutbox) -> None:
    if not settings.resend_api_key:
        raise MailError("RESEND_API_KEY is not set.")
    payload = {"from": settings.email_from, "to": m.to, "subject": m.subject, "text": m.body,
               "attachments": [{"filename": a["filename"], "content": a["b64"]} for a in m.attachments]}
    req = urllib.request.Request("https://api.resend.com/emails", data=json.dumps(payload).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {settings.resend_api_key}", "Content-Type": "application/json",
                                          "Idempotency-Key": f"sqb-outbox-{m.id}"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            if r.status >= 300:
                raise MailError(f"Resend answered {r.status}.")
    except urllib.error.HTTPError as e:
        raise MailError(f"Resend answered {e.code}: {e.read()[:200].decode(errors='replace')}") from e


def _send_console(m: EmailOutbox) -> None:
    log.info("EMAIL (console provider, not sent) to=%s subject=%s attachments=%s\n%s", m.to, m.subject,
             [a["filename"] for a in m.attachments], m.body)


PROVIDERS = {"smtp": _send_smtp, "resend": _send_resend, "console": _send_console}


def deliver_due(db: Session, limit: int = 20, now: datetime | None = None) -> dict:
    """Send queued messages whose next attempt is due. Returns counts. Never raises for a single bad message."""
    now = now or datetime.now(timezone.utc)
    provider = settings.email_provider
    if provider not in PROVIDERS:
        return {"sent": 0, "failed": 0, "skipped": "EMAIL_PROVIDER is 'none'; messages stay queued."}
    due = db.scalars(select(EmailOutbox).where(EmailOutbox.status == "Queued", EmailOutbox.next_attempt_at <= now)
                     .order_by(EmailOutbox.id).limit(limit)).all()
    sent = failed = 0
    for m in due:
        m.attempts += 1
        m.provider = provider
        try:
            PROVIDERS[provider](m)
            m.status, m.sent_at, m.last_error = "Sent", now, None
            sent += 1
        except Exception as e:  # provider errors are recorded on the message and retried
            m.last_error = str(e)[:300]
            if m.attempts >= MAX_ATTEMPTS:
                m.status = "Failed"
            else:
                m.next_attempt_at = now + timedelta(minutes=5 * 2 ** (m.attempts - 1))
            failed += 1
        db.commit()
    return {"sent": sent, "failed": failed}


def deliver_in_background() -> None:
    """BackgroundTasks entry point: own session, never raises."""
    from .database import SessionLocal
    if SessionLocal is None:
        return
    try:
        with SessionLocal() as db:
            deliver_due(db, limit=5)
    except Exception:  # pragma: no cover - logged, retried by cron
        log.exception("Background email delivery failed; the cron tick will retry.")
