"""Scheduled maintenance: celery -A app.worker worker --beat."""

import asyncio
from datetime import timedelta

from celery import Celery
from sqlalchemy import delete

from app import models  # noqa: F401  Registers every table.
from app.core.config import get_settings
from app.core.db import utcnow
from app.core.maintenance import owner_session
from app.demo.seed import seed_demo
from app.modules.audit.models import AuditLog
from app.modules.identity.models import UserSession
from app.modules.notifications.email import send_due
from app.modules.notifications.models import Notification

settings = get_settings()
celery = Celery("civitas", broker=settings.redis_url)
celery.conf.update(
    task_ignore_result=True,
    broker_connection_retry_on_startup=True,
    beat_schedule_filename="/tmp/celerybeat-schedule",  # noqa: S108
    beat_schedule={
        "retention": {"task": "civitas.apply_retention", "schedule": timedelta(hours=6)},
        **(
            {
                "demo-reset": {
                    "task": "civitas.reset_demo",
                    "schedule": timedelta(hours=settings.demo_reset_hours),
                }
            }
            if settings.demo_mode
            else {}
        ),
        **(
            {
                "emails": {
                    "task": "civitas.send_emails",
                    "schedule": timedelta(seconds=15),
                    # While the mail server is slow, runs must not pile up.
                    "options": {"expires": 15},
                }
            }
            if settings.email_enabled
            else {}
        ),
    },
)


async def apply_retention() -> None:
    now = utcnow()
    async with owner_session() as db:
        await db.execute(
            delete(AuditLog).where(
                AuditLog.created_at < now - timedelta(days=settings.audit_retention_days)
            )
        )
        await db.execute(
            delete(Notification).where(
                Notification.created_at < now - timedelta(days=settings.notification_retention_days)
            )
        )
        await db.execute(
            delete(UserSession).where(UserSession.expires_at < now - timedelta(days=30))
        )
        await db.commit()


@celery.task(name="civitas.apply_retention")  # type: ignore[untyped-decorator]
def retention_task() -> None:
    asyncio.run(apply_retention())


@celery.task(name="civitas.send_emails")  # type: ignore[untyped-decorator]
def send_emails_task() -> None:
    asyncio.run(send_due())


@celery.task(name="civitas.reset_demo")  # type: ignore[untyped-decorator]
def reset_demo_task() -> None:
    asyncio.run(seed_demo())
