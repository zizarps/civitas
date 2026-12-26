import uuid
from datetime import date, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, Index, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, utcnow
from app.core.tenancy import TenantMixin
from app.modules.geo.models import Sector


class OrganizationKind(StrEnum):
    NEIGHBORHOOD_COUNCIL = "neighborhood_council"
    SAFETY_COMMITTEE = "safety_committee"
    SENIORS_CLUB = "seniors_club"
    SPORTS_CLUB = "sports_club"
    OTHER = "other"


class RequestKind(StrEnum):
    ASSISTANCE = "assistance"
    NEIGHBORHOOD = "neighborhood"
    INFRASTRUCTURE = "infrastructure"


class InfrastructureTopic(StrEnum):
    LIGHTING = "lighting"
    ROADS = "roads"
    SIGNAGE = "signage"
    GREEN_AREAS = "green_areas"
    WATER = "water"
    WASTE = "waste"
    OTHER = "other"


class RequestStatus(StrEnum):
    RECEIVED = "received"
    REFERRED = "referred"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    REJECTED = "rejected"


S = RequestStatus
CLOSED = (S.RESOLVED, S.REJECTED)
TRANSITIONS: dict[RequestStatus, tuple[RequestStatus, ...]] = {
    S.RECEIVED: (S.REFERRED, S.IN_PROGRESS, *CLOSED),
    # Referring again sends the request to another department.
    S.REFERRED: (S.REFERRED, S.IN_PROGRESS, *CLOSED),
    S.IN_PROGRESS: (S.REFERRED, *CLOSED),
    S.RESOLVED: (S.IN_PROGRESS,),
    S.REJECTED: (S.IN_PROGRESS,),
}


class MeetingKind(StrEnum):
    MEETING = "meeting"
    ACTIVITY = "activity"


class Department(TenantMixin, Base):
    """A municipal office that receives referrals and answers for commitments."""

    __tablename__ = "departments"
    __table_args__ = (UniqueConstraint("organization_id", "name"),)

    name: Mapped[str] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(default=True)


class CommunityOrganization(TenantMixin, Base):
    __tablename__ = "community_organizations"
    __table_args__ = (UniqueConstraint("organization_id", "name"),)

    name: Mapped[str] = mapped_column(Text)
    kind: Mapped[OrganizationKind] = mapped_column(Text)
    sector_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("sectors.id", ondelete="SET NULL")
    )
    contact: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(default=True)

    sector: Mapped[Sector | None] = relationship(lazy="joined")


class RequestCounter(Base):
    """Gapless yearly numbering per organization."""

    __tablename__ = "community_request_counters"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True
    )
    year: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    last: Mapped[int]


class CommunityRequest(TenantMixin, Base):
    __tablename__ = "community_requests"
    __table_args__ = (
        UniqueConstraint("organization_id", "code"),
        CheckConstraint("satisfaction BETWEEN 1 AND 5", name="satisfaction_range"),
        CheckConstraint("(kind = 'infrastructure') = (topic IS NOT NULL)", name="topic_by_kind"),
        Index(None, "organization_id", "status"),
        Index(None, "organization_id", "created_at"),
    )

    code: Mapped[str] = mapped_column(Text)
    kind: Mapped[RequestKind] = mapped_column(Text)
    topic: Mapped[InfrastructureTopic | None] = mapped_column(Text)
    subject: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)
    address: Mapped[str | None] = mapped_column(Text)
    # How to reach whoever asked. Optional: a request is valid without it.
    contact: Mapped[str | None] = mapped_column(Text)
    sector_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("sectors.id", ondelete="SET NULL")
    )
    community_organization_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("community_organizations.id", ondelete="SET NULL")
    )
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id"))
    status: Mapped[RequestStatus] = mapped_column(Text, default=RequestStatus.RECEIVED)
    resolution: Mapped[str | None] = mapped_column(Text)
    satisfaction: Mapped[int | None]
    closed_at: Mapped[datetime | None]
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)
    version: Mapped[int] = mapped_column(default=1)

    sector: Mapped[Sector | None] = relationship(lazy="joined")
    community_organization: Mapped[CommunityOrganization | None] = relationship(lazy="joined")
    department: Mapped[Department | None] = relationship(lazy="joined")


class CommunityRequestEvent(TenantMixin, Base):
    """Append-only history of a request."""

    __tablename__ = "community_request_events"
    __table_args__ = (Index(None, "request_id", "created_at"),)

    request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("community_requests.id", ondelete="CASCADE")
    )
    actor_name: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(Text)
    message: Mapped[str | None] = mapped_column(Text)
    details: Mapped[dict[str, Any]] = mapped_column(default=dict)


class Meeting(TenantMixin, Base):
    __tablename__ = "community_meetings"
    __table_args__ = (Index(None, "organization_id", "starts_at"),)

    kind: Mapped[MeetingKind] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    starts_at: Mapped[datetime]
    place: Mapped[str] = mapped_column(Text)
    sector_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("sectors.id", ondelete="SET NULL")
    )
    community_organization_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("community_organizations.id", ondelete="SET NULL")
    )
    # A head count. Who attended is not recorded.
    attendance: Mapped[int | None]
    minutes: Mapped[str | None] = mapped_column(Text)
    is_cancelled: Mapped[bool] = mapped_column(default=False)

    sector: Mapped[Sector | None] = relationship(lazy="joined")
    community_organization: Mapped[CommunityOrganization | None] = relationship(lazy="joined")


class Commitment(TenantMixin, Base):
    __tablename__ = "community_commitments"
    __table_args__ = (Index(None, "organization_id", "due_on"),)

    description: Mapped[str] = mapped_column(Text)
    due_on: Mapped[date]
    department_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("departments.id"))
    # Where it was made, when it came from a meeting or a request.
    meeting_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("community_meetings.id", ondelete="SET NULL"), index=True
    )
    request_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("community_requests.id", ondelete="SET NULL"), index=True
    )
    completed_at: Mapped[datetime | None]
    completion_note: Mapped[str | None] = mapped_column(Text)

    department: Mapped[Department] = relationship(lazy="joined")
    meeting: Mapped[Meeting | None] = relationship(lazy="joined")
    request: Mapped[CommunityRequest | None] = relationship(lazy="joined")
