import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.core.tenancy import TenantMixin
from app.modules.geo.models import Sector
from app.modules.resources.models import Resource


class StaffMember(TenantMixin, Base):
    __tablename__ = "staff_members"
    __table_args__ = (UniqueConstraint("organization_id", "badge"),)

    # Links the person to a login account, when they have one.
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), unique=True
    )
    badge: Mapped[str] = mapped_column(Text)
    full_name: Mapped[str] = mapped_column(Text)
    position: Mapped[str] = mapped_column(Text)
    is_available: Mapped[bool] = mapped_column(default=True)


class Shift(TenantMixin, Base):
    __tablename__ = "shifts"
    __table_args__ = (
        CheckConstraint("ends_at > starts_at", name="positive_duration"),
        # The database itself refuses to book a person twice.
        ExcludeConstraint(
            ("staff_id", "="),
            (func.tstzrange(text("starts_at"), text("ends_at")), "&&"),
            name="ex_shifts_staff_overlap",
            using="gist",
        ),
        Index(None, "organization_id", "starts_at"),
    )

    staff_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("staff_members.id", ondelete="CASCADE"))
    resource_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("resources.id", ondelete="SET NULL"), index=True
    )
    sector_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("sectors.id", ondelete="SET NULL")
    )
    starts_at: Mapped[datetime]
    ends_at: Mapped[datetime]
    notes: Mapped[str | None] = mapped_column(Text)

    staff: Mapped[StaffMember] = relationship(lazy="joined")
    resource: Mapped[Resource | None] = relationship(lazy="joined")
    sector: Mapped[Sector | None] = relationship(lazy="joined")
