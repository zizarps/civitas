"""Emails for notifications, sent by the worker.

The notifications table is the queue: a row asks for an email in the same transaction as the
change it reports, so none is lost when the mail server or the worker is down.
"""

import asyncio
import logging
import smtplib
import ssl
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from email.message import EmailMessage
from email.utils import format_datetime, make_msgid, parseaddr
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import utcnow
from app.core.maintenance import owner_session
from app.modules.identity.models import Organization, User
from app.modules.notifications.models import Notification
from app.modules.notifications.service import wants_email

logger = logging.getLogger("civitas.email")

BATCH = 50
RETRY_AFTER = (timedelta(minutes=5), timedelta(minutes=15), timedelta(hours=1))
# An operational alert is misleading by then, for instance after email was off for days.
MAX_AGE = timedelta(days=1)
TIMEOUT_SECONDS = 15


def compose(address: str, subject: str, text: str) -> EmailMessage:
    message = EmailMessage()
    message["From"] = get_settings().mail_from
    message["To"] = address
    message["Subject"] = " ".join(subject.split())
    message["Date"] = format_datetime(utcnow())
    message["Auto-Submitted"] = "auto-generated"
    message.set_content(text)
    return message


def _sender_domain() -> str:
    return parseaddr(get_settings().mail_from)[1].rpartition("@")[2]


def _notice(notification: Notification, user: User, organization: Organization) -> EmailMessage:
    """Says what happened and where to read it. Addresses and notes stay in the application."""
    site = get_settings().allowed_origins[0]
    path = f"/incidentes?incidente={notification.incident_id}" if notification.incident_id else "/"
    when = notification.created_at.astimezone(ZoneInfo(organization.timezone))
    message = compose(
        user.email,
        notification.title,
        f"{notification.title}\n"
        f"{organization.name}, {when:%d-%m-%Y a las %H:%M}\n\n"
        f"Ver el detalle: {site}{path}\n\n"
        "Recibes este correo porque lo pediste en CIVITAS. "
        "Para dejar de recibirlo, abre Notificaciones y cambia tus preferencias.\n",
    )
    # A repeated delivery keeps its identifier, so mailboxes can discard it.
    message["Message-ID"] = f"<{notification.id}@{_sender_domain()}>"
    return message


@contextmanager
def _server() -> Iterator[smtplib.SMTP]:
    settings = get_settings()
    address = (settings.smtp_host, settings.smtp_port)
    tls = ssl.create_default_context()
    connection = (
        smtplib.SMTP_SSL(*address, timeout=TIMEOUT_SECONDS, context=tls)
        if settings.smtp_security == "tls"
        else smtplib.SMTP(*address, timeout=TIMEOUT_SECONDS)
    )
    with connection as smtp:
        if settings.smtp_security == "starttls":
            smtp.starttls(context=tls)
        if settings.smtp_user:
            smtp.login(settings.smtp_user, settings.smtp_password.get_secret_value())
        yield smtp


def _is_permanent(error: smtplib.SMTPException) -> bool:
    if isinstance(error, smtplib.SMTPRecipientsRefused):
        return all(code >= 500 for code, _ in error.recipients.values())
    return isinstance(error, smtplib.SMTPResponseException) and error.smtp_code >= 500


def _deliver(
    messages: list[tuple[uuid.UUID, EmailMessage]],
) -> tuple[set[uuid.UUID], set[uuid.UUID]]:
    """Returns what was sent and what the server refused for good. The rest is retried."""
    sent: set[uuid.UUID] = set()
    refused: set[uuid.UUID] = set()
    try:
        with _server() as smtp:
            for key, message in messages:
                try:
                    smtp.send_message(message)
                    sent.add(key)
                except smtplib.SMTPServerDisconnected:
                    raise
                except smtplib.SMTPException as error:
                    if _is_permanent(error):
                        refused.add(key)
                    # The error text can hold the address of the person.
                    logger.warning("Email %s not accepted: %s", key, type(error).__name__)
    except OSError as error:  # Includes every SMTPException.
        pending = len(messages) - len(sent) - len(refused)
        logger.warning("Mail server failed, %d emails pending: %s", pending, error)
    return sent, refused


async def _claim(now: datetime) -> list[tuple[uuid.UUID, EmailMessage]]:
    """Schedules the retry before sending, so a crash neither loses nor repeats at once."""
    async with owner_session() as db:
        rows = await db.execute(
            select(Notification, User, Organization)
            .join(User, User.id == Notification.user_id)
            .join(Organization, Organization.id == Notification.organization_id)
            .where(Notification.email_due_at <= now)
            .order_by(Notification.email_due_at)
            .limit(BATCH)
            .with_for_update(of=Notification, skip_locked=True)
        )
        messages = []
        for notification, user, organization in rows.all():
            attempt = notification.email_attempts
            notification.email_due_at = None
            if (
                notification.read_at is not None
                or notification.created_at < now - MAX_AGE
                or not user.is_active
                or not organization.is_active
                or not wants_email(user.preferences, notification.kind)
            ):
                continue
            notification.email_attempts = attempt + 1
            if attempt < len(RETRY_AFTER):
                notification.email_due_at = now + RETRY_AFTER[attempt]
            messages.append((notification.id, _notice(notification, user, organization)))
        await db.commit()
    return messages


async def send_due() -> int:
    """Sends the emails that are due and returns how many the mail server accepted."""
    messages = await _claim(utcnow())
    if not messages:
        return 0
    sent, refused = await asyncio.to_thread(_deliver, messages)
    if sent or refused:
        async with owner_session() as db:
            done = await db.scalars(select(Notification).where(Notification.id.in_(sent | refused)))
            for notification in done:
                notification.email_due_at = None
                if notification.id in sent:
                    notification.emailed_at = utcnow()
            await db.commit()
    return len(sent)


def send_test(address: str) -> None:
    """Checks the mail settings. Errors reach whoever runs the command."""
    message = compose(
        address,
        "Prueba de correo de CIVITAS",
        "Si lees esto, CIVITAS puede enviar avisos por correo.\n",
    )
    message["Message-ID"] = make_msgid(domain=_sender_domain())
    with _server() as smtp:
        smtp.send_message(message)
