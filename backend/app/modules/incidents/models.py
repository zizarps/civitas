import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from geoalchemy2 import Geometry
from sqlalchemy import ForeignKey, Index, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, column_property, mapped_column, relationship

from app.core.db import Base, utcnow
from app.core.tenancy import TenantMixin
from app.modules.geo.models import Sector
from app.modules.identity.models import User


class IncidentStatus(StrEnum):
    RECEIVED = "received"
    PENDING = "pending"
    ASSIGNED = "assigned"
    IN_PROGRESS = "in_progress"
    REFERRED = "referred"
    RESOLVED = "resolved"
    CANCELLED = "cancelled"
    ADMIN_CLOSED = "admin_closed"


S = IncidentStatus
FINAL_STATUSES = frozenset({S.RESOLVED, S.CANCELLED, S.ADMIN_CLOSED})
OPEN_STATUSES = tuple(status for status in S if status not in FINAL_STATUSES)

# What a person may do directly. "assigned" and "in_progress" are also reached
# through dispatch, which is the only way into "assigned".
TRANSITIONS: dict[IncidentStatus, frozenset[IncidentStatus]] = {
    S.RECEIVED: frozenset({S.PENDING, S.REFERRED, *FINAL_STATUSES}),
    S.PENDING: frozenset({S.REFERRED, *FINAL_STATUSES}),
    S.ASSIGNED: frozenset({S.IN_PROGRESS, S.REFERRED, *FINAL_STATUSES}),
    S.IN_PROGRESS: frozenset({S.REFERRED, *FINAL_STATUSES}),
    S.REFERRED: frozenset({S.PENDING, *FINAL_STATUSES}),
    S.RESOLVED: frozenset({S.PENDING, S.ADMIN_CLOSED}),
    S.CANCELLED: frozenset({S.PENDING}),
    S.ADMIN_CLOSED: frozenset({S.PENDING}),
}


class Priority(StrEnum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class IncidentSource(StrEnum):
    PHONE = "phone"
    PATROL = "patrol"
    CAMERA = "camera"
    WEB = "web"
    IN_PERSON = "in_person"


class IncidentCategory(TenantMixin, Base):
    __tablename__ = "incident_categories"

    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("incident_categories.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(Text)
    default_priority: Mapped[Priority] = mapped_column(Text, default=Priority.MEDIUM)
    is_active: Mapped[bool] = mapped_column(default=True)


class IncidentCounter(Base):
    """Gapless yearly numbering per organization."""

    __tablename__ = "incident_counters"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True
    )
    year: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    last: Mapped[int]


class Incident(TenantMixin, Base):
    __tablename__ = "incidents"
    __table_args__ = (
        UniqueConstraint("organization_id", "code"),
        Index(None, "organization_id", "reported_at"),
        Index(None, "organization_id", "status"),
    )

    code: Mapped[str] = mapped_column(Text)
    category_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("incident_categories.id"), index=True)
    subcategory_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("incident_categories.id"))
    priority: Mapped[Priority] = mapped_column(Text)
    status: Mapped[IncidentStatus] = mapped_column(Text, default=IncidentStatus.RECEIVED)
    source: Mapped[IncidentSource] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)
    address: Mapped[str | None] = mapped_column(Text)
    location: Mapped[Any] = mapped_column(
        Geometry("POINT", srid=4326, spatial_index=False), deferred=True
    )
    lng: Mapped[float] = column_property(func.ST_X(location))
    lat: Mapped[float] = column_property(func.ST_Y(location))
    # Derived from the location by PostGIS whenever it changes.
    sector_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("sectors.id", ondelete="SET NULL"), index=True
    )
    assignee_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    reported_at: Mapped[datetime] = mapped_column(default=utcnow)
    assigned_at: Mapped[datetime | None]
    attended_at: Mapped[datetime | None]
    closed_at: Mapped[datetime | None]
    closure_reason: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)
    # Optimistic lock: an update must name the version it was based on.
    version: Mapped[int] = mapped_column(default=1)

    category: Mapped[IncidentCategory] = relationship(foreign_keys=category_id, lazy="joined")
    subcategory: Mapped[IncidentCategory | None] = relationship(
        foreign_keys=subcategory_id, lazy="joined"
    )
    sector: Mapped[Sector | None] = relationship(lazy="joined")
    assignee: Mapped[User | None] = relationship(foreign_keys=assignee_id, lazy="joined")

    @property
    def is_open(self) -> bool:
        return self.status not in FINAL_STATUSES

    @property
    def title(self) -> str:
        return (self.subcategory or self.category).name


class IncidentEvent(TenantMixin, Base):
    """Append-only timeline."""

    __tablename__ = "incident_events"
    __table_args__ = (
        Index(None, "incident_id", "created_at"),
        Index(None, "organization_id", "created_at"),
    )

    incident_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("incidents.id", ondelete="CASCADE"))
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    actor_name: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(Text)
    message: Mapped[str | None] = mapped_column(Text)
    details: Mapped[dict[str, Any]] = mapped_column(default=dict)


class IncidentAttachment(TenantMixin, Base):
    __tablename__ = "incident_attachments"

    incident_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), index=True
    )
    uploaded_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    filename: Mapped[str] = mapped_column(Text)
    content_type: Mapped[str] = mapped_column(Text)
    size: Mapped[int]
    sha256: Mapped[str] = mapped_column(Text)
