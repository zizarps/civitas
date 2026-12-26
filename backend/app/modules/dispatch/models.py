import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import ForeignKey, Index, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.core.tenancy import TenantMixin
from app.modules.resources.models import Resource


class AssignmentStatus(StrEnum):
    PENDING = "pending"
    ACKNOWLEDGED = "acknowledged"
    EN_ROUTE = "en_route"
    ON_SCENE = "on_scene"
    COMPLETED = "completed"
    RELEASED = "released"


A = AssignmentStatus
ACTIVE_ASSIGNMENTS = (A.PENDING, A.ACKNOWLEDGED, A.EN_ROUTE, A.ON_SCENE)

# Steps can be skipped forwards (a crew may arrive before reporting), never backwards.
NEXT_STATUSES: dict[AssignmentStatus, frozenset[AssignmentStatus]] = {
    A.PENDING: frozenset({A.ACKNOWLEDGED, A.EN_ROUTE, A.ON_SCENE, A.RELEASED}),
    A.ACKNOWLEDGED: frozenset({A.EN_ROUTE, A.ON_SCENE, A.RELEASED}),
    A.EN_ROUTE: frozenset({A.ON_SCENE, A.RELEASED}),
    A.ON_SCENE: frozenset({A.COMPLETED, A.RELEASED}),
    A.COMPLETED: frozenset(),
    A.RELEASED: frozenset(),
}


class Assignment(TenantMixin, Base):
    __tablename__ = "assignments"
    __table_args__ = (
        # A unit attends one incident at a time, whatever the application does.
        Index(
            "uq_assignments_active_resource",
            "resource_id",
            unique=True,
            postgresql_where=text("ended_at IS NULL"),
        ),
    )

    incident_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), index=True
    )
    resource_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("resources.id"))
    status: Mapped[AssignmentStatus] = mapped_column(Text, default=AssignmentStatus.PENDING)
    assigned_by_name: Mapped[str] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    acknowledged_at: Mapped[datetime | None]
    arrived_at: Mapped[datetime | None]
    ended_at: Mapped[datetime | None]

    resource: Mapped[Resource] = relationship(lazy="joined")
