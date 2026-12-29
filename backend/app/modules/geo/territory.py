"""Drawing the municipality: its sectors and its places."""

import json
import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Response
from pydantic import Field
from sqlalchemy import func, select, text

from app.core.context import Context, require
from app.core.errors import AppError, Conflict
from app.core.events import Event, emit
from app.core.permissions import Permission as P
from app.core.schemas import Input, Point, ShortText
from app.modules.geo.models import PlaceKind, PointOfInterest, Sector
from app.modules.geo.router import MAP_READERS, Feature, place_feature, sector_feature
from app.modules.incidents.service import point_expression

router = APIRouter(prefix="/geo", tags=["geo"])

CanDraw = Annotated[Context, Depends(require(P.TERRITORY_MANAGE))]

Code = Annotated[str, Field(min_length=1, max_length=12)]
Boundary = Annotated[list[Point], Field(min_length=3, max_length=2000)]


class SectorCreate(Input):
    name: ShortText
    code: Code
    # Corners in order. The last one joins the first.
    boundary: Boundary


class SectorUpdate(Input):
    name: ShortText | None = None
    code: Code | None = None
    boundary: Boundary | None = None
    is_active: bool | None = None


class SectorSaved(Feature):
    # Neighbours that kept the part drawn over them.
    trimmed_by: list[str]


class PlaceCreate(Input):
    name: ShortText
    kind: PlaceKind
    address: ShortText | None = None
    location: Point


class PlaceUpdate(Input):
    name: ShortText | None = None
    kind: PlaceKind | None = None
    address: ShortText | None = None
    location: Point | None = None


# Crumbs under 1 % of the drawing are leftovers of two borders that almost match.
_TRIM = text("""
WITH drawn AS (
    SELECT ST_SetSRID(ST_GeomFromGeoJSON(:shape), 4326) AS geom
), neighbours AS (
    SELECT sectors.name, sectors.geom,
           ST_Area(ST_Intersection(sectors.geom, drawn.geom)) / ST_Area(drawn.geom) AS share
    FROM sectors JOIN drawn ON ST_Intersects(sectors.geom, drawn.geom)
    WHERE sectors.organization_id = :org_id
      AND sectors.is_active
      AND sectors.id IS DISTINCT FROM CAST(:sector_id AS uuid)
), rest AS (
    SELECT ST_Difference(
        drawn.geom,
        coalesce((SELECT ST_Union(geom) FROM neighbours), 'SRID=4326;POLYGON EMPTY'::geometry),
        0.000001
    ) AS geom
    FROM drawn
)
SELECT
    (SELECT ST_AsEWKT(ST_Multi(ST_Collect(part.geom)), 6)
     FROM rest, drawn, ST_Dump(ST_CollectionExtract(rest.geom, 3)) AS part
     WHERE ST_Area(part.geom) > ST_Area(drawn.geom) * 0.01),
    (SELECT array_agg(name ORDER BY name) FROM neighbours WHERE share > 0.005)
""")


async def _trim(
    ctx: Context, shape: str, sector_id: uuid.UUID | None = None
) -> tuple[str, list[str]]:
    """The drawing without the parts that already belong to other sectors."""
    row = (
        await ctx.db.execute(
            _TRIM,
            {
                "shape": shape,
                "org_id": ctx.org_id,
                "sector_id": str(sector_id) if sector_id else None,
            },
        )
    ).one()
    geometry, neighbours = row
    if geometry is None:
        raise Conflict("sector_taken", f"Esa zona ya pertenece a {', '.join(neighbours or [])}.")
    return geometry, neighbours or []


async def _shape(ctx: Context, boundary: list[Point]) -> str:
    ring = [[point.lng, point.lat] for point in boundary]
    shape = json.dumps({"type": "Polygon", "coordinates": [[*ring, ring[0]]]})
    if not await ctx.db.scalar(select(func.ST_IsValid(func.ST_GeomFromGeoJSON(shape)))):
        raise AppError(
            "invalid_boundary",
            "El borde se cruza consigo mismo. Mueve los puntos para que no se corte.",
            {"field": "boundary"},
        )
    return shape


async def _check_code(ctx: Context, code: str, sector_id: uuid.UUID | None = None) -> None:
    query = select(Sector.name).where(Sector.organization_id == ctx.org_id, Sector.code == code)
    if sector_id:
        query = query.where(Sector.id != sector_id)
    if name := await ctx.db.scalar(query):
        raise Conflict("duplicate_code", f"{name} ya usa el código {code}.", {"field": "code"})


def _announce(ctx: Context) -> None:
    emit(ctx.db, Event("territory.updated", permissions=MAP_READERS))


def _changes(body: Input, nullable: frozenset[str] = frozenset()) -> dict[str, Any]:
    changes = body.model_dump(exclude_unset=True)
    for name, value in changes.items():
        if value is None and name not in nullable:
            raise AppError("required_field", "Este dato es obligatorio.", {"field": name})
    return changes


@router.post("/sectors", status_code=201)
async def create_sector(ctx: CanDraw, body: SectorCreate) -> SectorSaved:
    await _check_code(ctx, body.code)
    geometry, neighbours = await _trim(ctx, await _shape(ctx, body.boundary))
    sector = Sector(organization_id=ctx.org_id, name=body.name, code=body.code, geom=geometry)
    ctx.db.add(sector)
    await ctx.db.flush()
    ctx.audit("sector.created", "sector", sector.id, name=sector.name)
    _announce(ctx)
    await ctx.commit()
    feature = await sector_feature(ctx, sector.id)
    return SectorSaved(**feature.model_dump(), trimmed_by=neighbours)


@router.patch("/sectors/{sector_id}")
async def update_sector(ctx: CanDraw, sector_id: uuid.UUID, body: SectorUpdate) -> SectorSaved:
    sector = await ctx.load(Sector, sector_id, lock=True)
    changes = _changes(body)
    if "code" in changes:
        await _check_code(ctx, changes["code"], sector.id)
    restored = changes.get("is_active", False) and not sector.is_active
    neighbours: list[str] = []
    if body.boundary is not None or restored:
        if body.boundary is not None:
            shape = await _shape(ctx, body.boundary)
        else:
            # Others may have taken its place while it was archived.
            shape = await ctx.db.scalar(
                select(func.ST_AsGeoJSON(Sector.geom, 15)).where(Sector.id == sector.id)
            )
        sector.geom, neighbours = await _trim(ctx, shape, sector.id)
    for name in changes.keys() - {"boundary"}:
        setattr(sector, name, changes[name])
    ctx.audit("sector.updated", "sector", sector.id, name=sector.name, fields=sorted(changes))
    _announce(ctx)
    await ctx.commit()
    feature = await sector_feature(ctx, sector.id)
    return SectorSaved(**feature.model_dump(), trimmed_by=neighbours)


@router.post("/points-of-interest", status_code=201)
async def create_place(ctx: CanDraw, body: PlaceCreate) -> Feature:
    place = PointOfInterest(
        organization_id=ctx.org_id,
        **body.model_dump(exclude={"location"}),
        location=point_expression(body.location),
    )
    ctx.db.add(place)
    await ctx.db.flush()
    ctx.audit("place.created", "place", place.id, name=place.name)
    _announce(ctx)
    await ctx.commit()
    return place_feature(await ctx.load(PointOfInterest, place.id, lock=True))


@router.patch("/points-of-interest/{place_id}")
async def update_place(ctx: CanDraw, place_id: uuid.UUID, body: PlaceUpdate) -> Feature:
    place = await ctx.load(PointOfInterest, place_id, lock=True)
    changes = _changes(body, frozenset({"address"}))
    for name in changes.keys() - {"location"}:
        setattr(place, name, changes[name])
    if body.location is not None:
        place.location = point_expression(body.location)
    ctx.audit("place.updated", "place", place.id, name=place.name, fields=sorted(changes))
    _announce(ctx)
    await ctx.commit()
    return place_feature(await ctx.load(PointOfInterest, place.id, lock=True))


@router.delete("/points-of-interest/{place_id}", status_code=204)
async def delete_place(ctx: CanDraw, place_id: uuid.UUID) -> Response:
    place = await ctx.load(PointOfInterest, place_id)
    ctx.audit("place.deleted", "place", place.id, name=place.name)
    await ctx.db.delete(place)
    _announce(ctx)
    await ctx.commit()
    return Response(status_code=204)
