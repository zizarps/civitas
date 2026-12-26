import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from geoalchemy2 import Geometry
from sqlalchemy import ForeignKey, Index, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, column_property, mapped_column, relationship

from app.core.db import Base
from app.core.tenancy import TenantMixin
from app.modules.geo.models import Sector


class ResourceKind(StrEnum):
    VEHICLE = "vehicle"
    MOTORCYCLE = "motorcycle"
    FOOT_TEAM = "foot_team"


class ResourceStatus(StrEnum):
    AVAILABLE = "available"
    ASSIGNED = "assigned"
    ON_SCENE = "on_scene"
    MAINTENANCE = "maintenance"
    OUT_OF_SERVICE = "out_of_service"


# Set by dispatch, never by hand.
BUSY_STATUSES = frozenset({ResourceStatus.ASSIGNED, ResourceStatus.ON_SCENE})


class LogKind(StrEnum):
    STATUS = "status"
    ODOMETER = "odometer"
    MAINTENANCE = "maintenance"
    ACTIVITY = "activity"
    NOVELTY = "novelty"


class Resource(TenantMixin, Base):
    __tablename__ = "resources"
    __table_args__ = (UniqueConstraint("organization_id", "code"),)

    code: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    kind: Mapped[ResourceKind] = mapped_column(Text)
    plate: Mapped[str | None] = mapped_column(Text)
    status: Mapped[ResourceStatus] = mapped_column(Text, default=ResourceStatus.AVAILABLE)
    sector_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("sectors.id", ondelete="SET NULL")
    )
    odometer_km: Mapped[int] = mapped_column(default=0)
    location: Mapped[Any | None] = mapped_column(
        Geometry("POINT", srid=4326, spatial_index=False), deferred=True
    )
    lng: Mapped[float | None] = column_property(func.ST_X(location))
    lat: Mapped[float | None] = column_property(func.ST_Y(location))
    located_at: Mapped[datetime | None]

    sector: Mapped[Sector | None] = relationship(lazy="joined")


class ResourceLog(TenantMixin, Base):
    __tablename__ = "resource_logs"
    __table_args__ = (Index(None, "resource_id", "created_at"),)

    resource_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("resources.id", ondelete="CASCADE"))
    actor_name: Mapped[str] = mapped_column(Text)
    kind: Mapped[LogKind] = mapped_column(Text)
    message: Mapped[str] = mapped_column(Text)
    odometer_km: Mapped[int | None]
