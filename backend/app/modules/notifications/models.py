import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import ForeignKey, Index, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.core.tenancy import TenantMixin


class NotificationKind(StrEnum):
    CRITICAL_INCIDENT = "critical_incident"
    ASSIGNMENT = "assignment"
    INCIDENT_CLOSED = "incident_closed"


class Notification(TenantMixin, Base):
    __tablename__ = "notifications"
    __table_args__ = (
        Index(None, "user_id", "created_at"),
        Index(None, "email_due_at", postgresql_where=text("email_due_at IS NOT NULL")),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[NotificationKind] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    body: Mapped[str | None] = mapped_column(Text)
    incident_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE")
    )
    read_at: Mapped[datetime | None]
    # When the worker should send the next email, if one is pending.
    email_due_at: Mapped[datetime | None]
    email_attempts: Mapped[int] = mapped_column(default=0)
    emailed_at: Mapped[datetime | None]
