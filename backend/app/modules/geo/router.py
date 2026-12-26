import json
import uuid
from datetime import timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func, select, text

from app.core.context import Context, require
from app.core.db import utcnow
from app.core.permissions import Permission as P
from app.demo.city import city
from app.modules.geo.models import PointOfInterest, Sector
from app.modules.identity.models import Organization
from app.modules.incidents.models import Incident
from app.modules.incidents.router import CanRead, Filter
from app.modules.incidents.service import visible

router = APIRouter(prefix="/geo", tags=["geo"])

CanSeeMap = Annotated[
    Context, Depends(require(P.INCIDENTS_READ, P.INCIDENTS_READ_ASSIGNED, P.RESOURCES_READ))
]
CanAggregate = Annotated[Context, Depends(require(P.ANALYTICS_READ, P.OPERATIONS_READ))]

MAX_FEATURES = 2000
# Cells with fewer incidents are withheld so that a cell cannot point to one household.
MIN_CELL_COUNT = 3


class Feature(BaseModel):
    type: Literal["Feature"] = "Feature"
    id: str
    geometry: dict[str, Any]
    properties: dict[str, Any]


class FeatureCollection(BaseModel):
    type: Literal["FeatureCollection"] = "FeatureCollection"
    features: list[Feature]
    truncated: bool = False


class SearchResult(BaseModel):
    kind: Literal["incident", "poi", "sector"]
    id: uuid.UUID
    label: str
    detail: str | None
    lng: float
    lat: float


def _point(lng: float, lat: float) -> dict[str, Any]:
    return {"type": "Point", "coordinates": [lng, lat]}


@router.get("/sectors")
async def sectors(ctx: CanSeeMap) -> FeatureCollection:
    rows = await ctx.db.execute(
        select(Sector.id, Sector.name, Sector.code, func.ST_AsGeoJSON(Sector.geom, 6))
        .where(Sector.organization_id == ctx.org_id)
        .order_by(Sector.code)
    )
    return FeatureCollection(
        features=[
            Feature(
                id=str(row_id),
                geometry=json.loads(geometry),
                properties={"id": str(row_id), "name": name, "code": code},
            )
            for row_id, name, code, geometry in rows
        ]
    )


@router.get("/base-map")
async def base_map(ctx: CanSeeMap) -> FeatureCollection | None:
    """Streets and landscape of an invented town. Null where the real cartography applies."""
    organization = await ctx.db.get_one(Organization, ctx.org_id)
    if not organization.is_demo:
        return None
    return FeatureCollection(
        features=[Feature.model_validate(item) for item in city(organization.slug).features()]
    )


@router.get("/incidents")
async def incidents(ctx: CanRead, filters: Filter) -> FeatureCollection:
    rows = (
        await ctx.db.scalars(
            select(Incident)
            .where(visible(ctx), *filters.conditions())
            .order_by(Incident.reported_at.desc())
            .limit(MAX_FEATURES + 1)
        )
    ).all()
    return FeatureCollection(
        truncated=len(rows) > MAX_FEATURES,
        features=[
            Feature(
                id=str(row.id),
                geometry=_point(row.lng, row.lat),
                properties={
                    "id": str(row.id),
                    "code": row.code,
                    "category": row.category.name,
                    "priority": row.priority,
                    "status": row.status,
                    "address": row.address,
                },
            )
            for row in rows[:MAX_FEATURES]
        ],
    )


@router.get("/points-of-interest")
async def points_of_interest(ctx: CanSeeMap) -> FeatureCollection:
    rows = await ctx.db.scalars(
        select(PointOfInterest).where(PointOfInterest.organization_id == ctx.org_id)
    )
    return FeatureCollection(
        features=[
            Feature(
                id=str(row.id),
                geometry=_point(row.lng, row.lat),
                properties={"id": str(row.id), "name": row.name, "kind": row.kind},
            )
            for row in rows
        ]
    )


_HEXGRID = text("""
WITH points AS (
    SELECT ST_Transform(location, 3857) AS geom
    FROM incidents
    WHERE organization_id = :org_id
      AND reported_at >= :since
      AND (CAST(:category_id AS uuid) IS NULL OR category_id = CAST(:category_id AS uuid))
), cells AS (
    SELECT hex.i, hex.j, hex.geom, count(*) AS total
    FROM (SELECT ST_SetSRID(ST_Extent(geom)::geometry, 3857) AS box FROM points) AS extent
    CROSS JOIN LATERAL ST_HexagonGrid(:size, extent.box) AS hex
    JOIN points ON ST_Intersects(points.geom, hex.geom)
    WHERE extent.box IS NOT NULL
    GROUP BY hex.i, hex.j, hex.geom
)
SELECT i, j, total, ST_AsGeoJSON(ST_Transform(geom, 4326), 6)
FROM cells WHERE total >= :min_count
""")


@router.get("/density")
async def density(
    ctx: CanAggregate,
    days: Annotated[int, Query(ge=1, le=365)] = 90,
    category_id: uuid.UUID | None = None,
    cell_metres: Annotated[int, Query(ge=200, le=2000)] = 350,
) -> FeatureCollection:
    """Historic incidents aggregated in a hexagonal grid. Never individual locations."""
    rows = await ctx.db.execute(
        _HEXGRID,
        {
            "org_id": ctx.org_id,
            "since": utcnow() - timedelta(days=days),
            "category_id": str(category_id) if category_id else None,
            "size": cell_metres,
            "min_count": MIN_CELL_COUNT,
        },
    )
    return FeatureCollection(
        features=[
            Feature(id=f"{i}:{j}", geometry=json.loads(geometry), properties={"total": total})
            for i, j, total, geometry in rows
        ]
    )


@router.get("/search")
async def search(
    ctx: CanRead, q: Annotated[str, Query(min_length=2, max_length=100)]
) -> list[SearchResult]:
    """Search the organization's own places. Queries never leave the platform."""
    term = "%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    results: list[SearchResult] = []
    centroid = func.ST_PointOnSurface(Sector.geom)
    for row_id, name, code, lng, lat in await ctx.db.execute(
        select(Sector.id, Sector.name, Sector.code, func.ST_X(centroid), func.ST_Y(centroid))
        .where(Sector.organization_id == ctx.org_id, Sector.name.ilike(term, escape="\\"))
        .limit(4)
    ):
        results.append(
            SearchResult(
                kind="sector", id=row_id, label=name, detail=f"Sector {code}", lng=lng, lat=lat
            )
        )
    for poi in await ctx.db.scalars(
        select(PointOfInterest)
        .where(
            PointOfInterest.organization_id == ctx.org_id,
            PointOfInterest.name.ilike(term, escape="\\")
            | PointOfInterest.address.ilike(term, escape="\\"),
        )
        .limit(5)
    ):
        results.append(
            SearchResult(
                kind="poi",
                id=poi.id,
                label=poi.name,
                detail=poi.address,
                lng=poi.lng,
                lat=poi.lat,
            )
        )
    for incident in await ctx.db.scalars(
        select(Incident)
        .where(
            visible(ctx),
            Incident.address.ilike(term, escape="\\") | Incident.code.ilike(term, escape="\\"),
        )
        .order_by(Incident.reported_at.desc())
        .limit(6)
    ):
        results.append(
            SearchResult(
                kind="incident",
                id=incident.id,
                label=incident.address or incident.code,
                detail=f"{incident.code}, {incident.category.name}",
                lng=incident.lng,
                lat=incident.lat,
            )
        )
    return results
