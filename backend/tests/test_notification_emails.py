import threading
from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
from pydantic import ValidationError
from sqlalchemy import select, update

from app.cli import send_test_email
from app.core.config import Settings, get_settings
from app.core.db import utcnow
from app.core.maintenance import owner_session
from app.modules.identity.models import Organization, User
from app.modules.notifications.email import RETRY_AFTER, send_due
from app.modules.notifications.models import Notification
from devtools.smtp_server import MailServer
from tests.conftest import Tenant


@pytest.fixture
def mail(monkeypatch: pytest.MonkeyPatch) -> Iterator[MailServer]:
    server = MailServer(0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    settings = get_settings()
    monkeypatch.setattr(settings, "smtp_host", "127.0.0.1")
    monkeypatch.setattr(settings, "smtp_port", server.port)
    monkeypatch.setattr(settings, "smtp_security", "none")
    monkeypatch.setattr(settings, "mail_from", "CIVITAS <avisos@municipio.example>")
    yield server
    server.shutdown()
    server.server_close()


async def subscribe(town: Tenant, role: str = "supervisor", **preferences: Any) -> None:
    client = await town.as_(role)
    body = {"muted": [], "email": ["critical_incident"], **preferences}
    response = await client.put("/notifications/preferences", json=body)
    assert response.status_code == 200, response.text


async def set_user(town: Tenant, role: str, **values: Any) -> None:
    async with owner_session() as db:
        await db.execute(update(User).where(User.id == town.users[role]).values(**values))
        await db.commit()


async def notification(town: Tenant, role: str = "supervisor") -> Notification:
    async with owner_session() as db:
        query = select(Notification).where(Notification.user_id == town.users[role])
        return (await db.scalars(query)).one()


async def make_due(town: Tenant) -> None:
    async with owner_session() as db:
        await db.execute(
            update(Notification)
            .where(Notification.organization_id == town.id, Notification.email_due_at.is_not(None))
            .values(email_due_at=utcnow())
        )
        await db.commit()


async def test_only_who_asked_gets_an_email(town: Tenant, mail: MailServer) -> None:
    await subscribe(town)
    incident = await town.incident(priority="critical", address="Calle Reservada 123")
    assert await send_due() == 1
    assert await send_due() == 0

    [message] = mail.messages
    assert message["To"] == town.emails["supervisor"]
    assert message["Subject"] == f"Incidente crítico {incident['code']}"
    text = message.get_content()
    assert f"http://test/incidentes?incidente={incident['id']}" in text
    assert "Calle Reservada" not in text, "the address stays in the application"
    assert (await notification(town)).emailed_at is not None


async def test_preferences_are_personal_and_email_starts_off(
    town: Tenant, mail: MailServer
) -> None:
    await subscribe(town)
    mine = await (await town.as_("supervisor")).get("/notifications/preferences")
    other = await (await town.as_("security_director")).get("/notifications/preferences")
    assert mine.json() == {"muted": [], "email": ["critical_incident"], "email_available": True}
    assert other.json()["email"] == []


async def test_muting_a_notification_silences_its_email(town: Tenant, mail: MailServer) -> None:
    await subscribe(town, muted=["critical_incident"])
    await town.incident(priority="critical")
    assert await send_due() == 0


@pytest.mark.parametrize("change", ["read", "unsubscribed", "deactivated", "closed_town", "old"])
async def test_an_email_that_stopped_making_sense_is_not_sent(
    town: Tenant, mail: MailServer, change: str
) -> None:
    await subscribe(town)
    await town.incident(priority="critical")
    match change:
        case "read":
            await (await town.as_("supervisor")).post("/notifications/read")
        case "unsubscribed":
            await subscribe(town, email=[])
        case "deactivated":
            await set_user(town, "supervisor", is_active=False)
        case "closed_town" | "old":
            async with owner_session() as db:
                if change == "old":
                    await db.execute(
                        update(Notification)
                        .where(Notification.organization_id == town.id)
                        .values(created_at=utcnow() - timedelta(days=2))
                    )
                else:
                    await db.execute(
                        update(Organization)
                        .where(Organization.id == town.id)
                        .values(is_active=False)
                    )
                await db.commit()
    assert await send_due() == 0
    assert (await notification(town)).email_due_at is None


async def test_emails_wait_while_the_mail_server_is_down(
    town: Tenant, mail: MailServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    await subscribe(town)
    monkeypatch.setattr(get_settings(), "smtp_port", 1)
    await town.incident(priority="critical")
    assert await send_due() == 0
    waiting = await notification(town)
    assert waiting.email_attempts == 1
    assert waiting.email_due_at is not None and waiting.email_due_at > utcnow()

    monkeypatch.setattr(get_settings(), "smtp_port", mail.port)
    assert await send_due() == 0, "the retry waits for its time"
    await make_due(town)
    assert await send_due() == 1


async def test_retries_end(town: Tenant, mail: MailServer) -> None:
    await subscribe(town)
    await set_user(town, "supervisor", email=f"ocupado-{town.id}@test.example")
    await town.incident(priority="critical")
    for _ in range(len(RETRY_AFTER) + 1):
        assert (await notification(town)).email_due_at is not None
        await make_due(town)
        assert await send_due() == 0
    assert (await notification(town)).email_due_at is None


async def test_a_refused_address_does_not_hold_the_others(town: Tenant, mail: MailServer) -> None:
    for role in ("supervisor", "municipal_admin"):
        await subscribe(town, role)
    await set_user(town, "supervisor", email=f"rechazado-{town.id}@test.example")
    await town.incident(priority="critical")
    assert await send_due() == 1
    assert mail.messages[0]["To"] == town.emails["municipal_admin"]
    refused = await notification(town)
    assert refused.email_due_at is None and refused.emailed_at is None


async def test_nothing_is_sent_without_the_encryption_that_was_asked(
    town: Tenant, mail: MailServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    await subscribe(town)
    monkeypatch.setattr(get_settings(), "smtp_security", "starttls")
    await town.incident(priority="critical")
    assert await send_due() == 0
    assert mail.messages == []


async def test_without_a_mail_server_no_email_is_queued(town: Tenant) -> None:
    await subscribe(town)
    preferences = await (await town.as_("supervisor")).get("/notifications/preferences")
    assert preferences.json()["email_available"] is False
    await town.incident(priority="critical")
    assert (await notification(town)).email_due_at is None


def test_the_command_sends_a_test_email(mail: MailServer) -> None:
    send_test_email("alguien@test.example")
    assert mail.messages[0]["To"] == "alguien@test.example"
    with pytest.raises(SystemExit, match="did not accept"):
        send_test_email("rechazado@test.example")


def test_unsafe_or_incomplete_mail_settings_are_refused() -> None:
    with pytest.raises(ValidationError, match="MAIL_FROM"):
        Settings(smtp_host="mail.example")
    with pytest.raises(ValidationError, match="in the clear"):
        Settings(smtp_security="none", smtp_password="secret")
    assert not Settings(
        smtp_host="mail.example", mail_from="a@mail.example", demo_mode=True
    ).email_enabled
