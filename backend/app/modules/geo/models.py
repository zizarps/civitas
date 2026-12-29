from enum import StrEnum
from typing import Any

from geoalchemy2 import Geometry
from sqlalchemy import Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, column_property, mapped_column

from app.core.db import Base
from app.core.tenancy import TenantMixin


class PlaceKind(StrEnum):
    MUNICIPAL = "municipal"
    HEALTH = "health"
    SCHOOL = "school"
    COMMUNITY = "community"
    OTHER = "other"


class Sector(TenantMixin, Base):
    __tablename__ = "sectors"
    __table_args__ = (UniqueConstraint("organization_id", "code"),)

    name: Mapped[str] = mapped_column(Text)
    code: Mapped[str] = mapped_column(Text)
    # An archived sector leaves the map and keeps its name in past records.
    is_active: Mapped[bool] = mapped_column(default=True)
    geom: Mapped[Any] = mapped_column(
        Geometry("MULTIPOLYGON", srid=4326, spatial_index=False), deferred=True
    )


class PointOfInterest(TenantMixin, Base):
    __tablename__ = "points_of_interest"

    name: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(Text)
    address: Mapped[str | None] = mapped_column(Text)
    location: Mapped[Any] = mapped_column(
        Geometry("POINT", srid=4326, spatial_index=False), deferred=True
    )
    lng: Mapped[float] = column_property(func.ST_X(location))
    lat: Mapped[float] = column_property(func.ST_Y(location))
