"""Email outbox with retry and PDF attachments. Emails are queued in the database after the business transaction succeeds.

Status values (always truthful):
  queued       waiting to be delivered
  sending      claimed by one worker right now (prevents double sends when two websites run)
  sent         the SMTP server accepted the message
  failed       SMTP error; retried up to MAX_ATTEMPTS (the error text is shown in the app)
  logged_only  SMTP is not configured, so the message is recorded but NOT delivered. It is sent automatically
               once SMTP is configured.
"""
from __future__ import annotations

import html
import logging
import smtplib
import ssl
from email.message import EmailMessage

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..config import settings
from ..database import Booking, NotificationLog, SessionLocal, utcnow

log = logging.getLogger("konkanbite.email")
MAX_ATTEMPTS = 3


def smtp_configured() -> bool:
    return bool(settings.SMTP_HOST)


def smtp_status() -> dict:
    """What an admin needs to know to fix email, without exposing the password."""
    problems = []
    if not settings.SMTP_HOST:
        problems.append("SMTP_HOST is empty in .env")
    if settings.SMTP_HOST and not settings.SMTP_USER:
        problems.append("SMTP_USER is empty (most providers require a login)")
    if settings.SMTP_HOST and settings.SMTP_USER and not settings.SMTP_PASSWORD:
        problems.append("SMTP_PASSWORD is empty (Gmail needs an App Password)")
    if settings.SMTP_USE_SSL and settings.SMTP_PORT == 587:
        problems.append("SMTP_USE_SSL=true normally goes with port 465, not 587")
    return {"configured": smtp_configured() and not problems, "host": settings.SMTP_HOST or None, "port": settings.SMTP_PORT,
            "user": settings.SMTP_USER or None, "password_set": bool(settings.SMTP_PASSWORD), "sender": settings.email_sender,
            "mode": "SSL" if settings.SMTP_USE_SSL else ("STARTTLS" if settings.SMTP_USE_TLS else "plain"), "problems": problems}


def _html_wrap(title: str, body_text: str) -> str:
    safe = html.escape(body_text).replace("\n", "<br>")
    return (f"<div style='font-family:Arial,sans-serif;max-width:560px;margin:auto;border:1px solid #e3d9c5;"
            f"border-radius:12px;overflow:hidden'><div style='background:#0f5c4d;color:#fff;padding:16px 20px;"
            f"font-size:18px'>KonkanBite &middot; {html.escape(title)}</div><div style='padding:20px;color:#2b2b2b;"
            f"line-height:1.5'>{safe}</div></div>")


def queue_email(db: Session, *, to: str, subject: str, body: str, kind: str, audience: str = "user", ref: str = "",
                user_id: int | None = None, venue_id: str | None = None, attach_booking_ref: str = "") -> NotificationLog:
    row = NotificationLog(recipient=to, audience=audience, kind=kind, subject=subject, body_text=body,
                          body_html=_html_wrap(subject, body), related_ref=ref, related_user_id=user_id,
                          related_venue_id=venue_id, attach_booking_ref=attach_booking_ref, status="queued")
    db.add(row)
    db.commit()
    return row


def _build_message(row: NotificationLog, pdf: bytes | None) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = settings.email_sender
    msg["To"] = row.recipient
    msg["Subject"] = row.subject
    msg.set_content(row.body_text)
    msg.add_alternative(row.body_html, subtype="html")
    if pdf:
        msg.add_attachment(pdf, maintype="application", subtype="pdf", filename=f"KonkanBite-booking-{row.attach_booking_ref}.pdf")
    return msg


def _smtp_send(msg: EmailMessage) -> None:
    ctx = ssl.create_default_context()
    if settings.SMTP_USE_SSL:
        server = smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, timeout=settings.SMTP_TIMEOUT_SECONDS, context=ctx)
    else:
        server = smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=settings.SMTP_TIMEOUT_SECONDS)
    with server:
        server.ehlo()
        if settings.SMTP_USE_TLS and not settings.SMTP_USE_SSL:
            server.starttls(context=ctx)
            server.ehlo()
        if settings.SMTP_USER:
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        server.send_message(msg)


def friendly_error(exc: Exception) -> str:
    text = f"{type(exc).__name__}: {exc}"
    if isinstance(exc, smtplib.SMTPAuthenticationError):
        return ("The mail server rejected the login. For Gmail use an App Password (Google Account > Security > 2-Step "
                "Verification > App passwords), not your normal password. " + text)[:500]
    if isinstance(exc, (smtplib.SMTPConnectError, ConnectionError, TimeoutError, OSError)):
        return ("Could not connect to the mail server. Check SMTP_HOST / SMTP_PORT, your internet connection and that "
                "your network allows outgoing mail. " + text)[:500]
    return text[:500]


def _pdf_for(db: Session, ref: str) -> bytes | None:
    if not ref:
        return None
    from . import booking_service as bs  # local import: avoids a circular import
    b = db.scalar(select(Booking).where(Booking.reference == ref))
    if not b:
        return None
    from .pdf_service import booking_pdf
    return booking_pdf(bs.details(db, b))


def deliver_pending() -> dict:
    """Deliver queued emails and retry failed ones. Safe to call from several processes at once."""
    counts = {"sent": 0, "failed": 0, "logged_only": 0}
    db = SessionLocal()
    try:
        waiting = ["queued", "failed"] + (["logged_only"] if smtp_configured() else [])
        ids = db.scalars(select(NotificationLog.id).where(NotificationLog.status.in_(waiting), NotificationLog.attempts < MAX_ATTEMPTS)
                         .order_by(NotificationLog.id)).all()
        for row_id in ids:
            if not smtp_configured():
                n = db.execute(update(NotificationLog).where(NotificationLog.id == row_id, NotificationLog.status.in_(["queued", "failed"]))
                               .values(status="logged_only", error="SMTP is not configured (SMTP_HOST is empty in .env), so this message "
                                                                    "was recorded but not delivered.")).rowcount
                db.commit()
                counts["logged_only"] += n
                continue
            # Claim the row so only one process sends it.
            claimed = db.execute(update(NotificationLog).where(NotificationLog.id == row_id, NotificationLog.status.in_(waiting))
                                 .values(status="sending")).rowcount
            db.commit()
            if not claimed:
                continue
            row = db.get(NotificationLog, row_id)
            row.attempts += 1
            try:
                pdf = _pdf_for(db, row.attach_booking_ref)
                _smtp_send(_build_message(row, pdf))
                row.status, row.sent_at, row.error = "sent", utcnow(), ""
                counts["sent"] += 1
            except Exception as exc:  # network/auth errors must never crash a request
                row.status, row.error = "failed", friendly_error(exc)
                counts["failed"] += 1
                log.warning("Email %s failed (attempt %s): %s", row.id, row.attempts, exc)
            db.commit()
    finally:
        db.close()
    return counts


def send_test_email(to: str) -> dict:
    """Send one real message right now and report exactly what happened (used by `python -m backend.email_check`)."""
    st = smtp_status()
    if not smtp_configured():
        return {"ok": False, "error": "SMTP_HOST is empty. Fill in the SMTP_* lines in .env and restart.", **st}
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = settings.email_sender, to, "KonkanBite test email"
    msg.set_content("If you can read this, KonkanBite can send email.")
    try:
        _smtp_send(msg)
    except Exception as exc:
        return {"ok": False, "error": friendly_error(exc), **st}
    return {"ok": True, "message": f"Test email accepted by {settings.SMTP_HOST} for {to}.", **st}
