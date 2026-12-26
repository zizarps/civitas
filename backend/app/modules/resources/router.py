import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import Field
from sqlalchemy import select

from app.core.context import Context, require
from app.core.errors import AppError, Conflict, Forbidden
from app.core.events import Event, emit
from app.core.permissions import Permission as P
from app.core.schemas import Input, LongText, Point, Schema, ShortText
from app.modules.dispatch.models import Assignment
from app.modules.geo.models import Sector
from app.modules.incidents.models import Incident
from app.modules.incidents.schemas import Ref
from app.modules.incidents.service import crew_resources, point_expression
from app.modules.resources.models import (
    BUSY_STATUSES,
    LogKind,
    Resource,
    ResourceKind,
    ResourceLog,
    ResourceStatus,
)

router = APIRouter(prefix="/resources", tags=["resources"])

CanRead = Annotated[Context, Depends(require(P.RESOURCES_READ))]
CanManage = Annotated[Context, Depends(require(P.RESOURCES_MANAGE))]
CanLog = Annotated[Context, Depends(require(P.RESOURCES_LOG))]


class ResourceOut(Schema):
    id: uuid.UUID
    code: str
    name: str
    kind: ResourceKind
    plate: str | None
    status: ResourceStatus
    sector: Ref | None
    odometer_km: int
    lng: float | None
    lat: float | None
    located_at: datetime | None


class ResourceListItem(ResourceOut):
    incident_id: uuid.UUID | None
    incident_code: str | None


class ResourceCreate(Input):
    code: ShortText
    name: ShortText
    kind: ResourceKind
    plate: ShortText | None = None
    sector_id: uuid.UUID | None = None
    odometer_km: Annotated[int, Field(ge=0, le=5_000_000)] = 0
    location: Point | None = None


class ResourceUpdate(Input):
    name: ShortText | None = None
    plate: ShortText | None = None
    sector_id: uuid.UUID | None = None
    status: (
        Literal[ResourceStatus.AVAILABLE, ResourceStatus.MAINTENANCE, ResourceStatus.OUT_OF_SERVICE]
        | None
    ) = None
    reason: LongText | None = None


class LogCreate(Input):
    kind: Literal[LogKind.ODOMETER, LogKind.MAINTENANCE, LogKind.ACTIVITY, LogKind.NOVELTY]
    message: LongText
    odometer_km: Annotated[int, Field(ge=0, le=5_000_000)] | None = None


class LogOut(Schema):
    id: uuid.UUID
    kind: LogKind
    actor_name: str
    message: str
    odometer_km: int | None
    created_at: datetime


def _log(
    ctx: Context, resource: Resource, kind: LogKind, message: str, km: int | None = None
) -> ResourceLog:
    log = ResourceLog(
        organization_id=ctx.org_id,
        resource_id=resource.id,
        actor_name=ctx.user.full_name,
        kind=kind,
        message=message,
        odometer_km=km,
    )
    ctx.db.add(log)
    return log


async def _reload(ctx: Context, resource_id: uuid.UUID) -> ResourceOut:
    ctx.db.expire_all()
    return ResourceOut.model_validate(await ctx.load(Resource, resource_id))


@router.get("")
async def list_resources(ctx: CanRead) -> list[ResourceListItem]:
    rows = await ctx.db.execute(
        select(Resource, Incident.id, Incident.code)
        .outerjoin(
            Assignment,
            (Assignment.resource_id == Resource.id) & Assignment.ended_at.is_(None),
        )
        .outerjoin(Incident, Incident.id == Assignment.incident_id)
        .where(Resource.organization_id == ctx.org_id)
        .order_by(Resource.code)
    )
    return [
        ResourceListItem(
            **ResourceOut.model_validate(resource).model_dump(),
            incident_id=incident_id,
            incident_code=incident_code,
        )
        for resource, incident_id, incident_code in rows
    ]


@router.post("", status_code=201)
async def create_resource(ctx: CanManage, body: ResourceCreate) -> ResourceOut:
    if body.sector_id:
        await ctx.load(Sector, body.sector_id)
    duplicated = await ctx.db.scalar(
        select(Resource.id).where(
            Resource.organization_id == ctx.org_id, Resource.code == body.code
        )
    )
    if duplicated:
        raise Conflict("duplicate_code", f"Ya existe un recurso con el código {body.code}.")
    values = body.model_dump(exclude={"location"})
    resource = Resource(organization_id=ctx.org_id, **values)
    if body.location:
        resource.location = point_expression(body.location)
    ctx.db.add(resource)
    await ctx.db.flush()
    ctx.audit("resource.created", "resource", resource.id, code=resource.code)
    emit(ctx.db, Event("resource.updated", {"id": resource.id}, (P.RESOURCES_READ,)))
    await ctx.commit()
    return await _reload(ctx, resource.id)


@router.patch("/{resource_id}")
async def update_resource(
    ctx: CanManage, resource_id: uuid.UUID, body: ResourceUpdate
) -> ResourceOut:
    resource = await ctx.load(Resource, resource_id, lock=True)
    changes = body.model_dump(exclude_unset=True, exclude={"reason"})
    if changes.get("sector_id"):
        await ctx.load(Sector, changes["sector_id"])
    if changes.get("name", "") is None:
        raise AppError("required_field", "El nombre es obligatorio.", {"field": "name"})
    status = changes.pop("status", None)
    if status is not None and status != resource.status:
        if resource.status in BUSY_STATUSES:
            raise Conflict(
                "resource_busy", "Libera la unidad desde el despacho antes de cambiar su estado."
            )
        _log(
            ctx,
            resource,
            LogKind.STATUS,
            body.reason or "Cambio de estado",
        )
        resource.status = status
        changes["status"] = status
    for name in changes.keys() - {"status"}:
        setattr(resource, name, changes[name])
    ctx.audit("resource.updated", "resource", resource.id, fields=sorted(changes))
    emit(ctx.db, Event("resource.updated", {"id": resource.id}, (P.RESOURCES_READ,)))
    await ctx.commit()
    return await _reload(ctx, resource_id)


@router.get("/{resource_id}/logs")
async def list_logs(ctx: CanRead, resource_id: uuid.UUID) -> list[LogOut]:
    await ctx.load(Resource, resource_id)
    rows = await ctx.db.scalars(
        select(ResourceLog)
        .where(ResourceLog.resource_id == resource_id)
        .order_by(ResourceLog.created_at.desc())
        .limit(100)
    )
    return [LogOut.model_validate(row) for row in rows]


@router.post("/{resource_id}/logs", status_code=201)
async def add_log(ctx: CanLog, resource_id: uuid.UUID, body: LogCreate) -> LogOut:
    resource = await ctx.load(Resource, resource_id, lock=True)
    if not ctx.can(P.RESOURCES_READ):
        mine = (await ctx.db.scalars(crew_resources(ctx.user.id))).all()
        if resource.id not in mine:
            raise Forbidden("not_your_unit", "Solo puedes registrar novedades de tu unidad.")
    if body.kind == LogKind.ODOMETER and body.odometer_km is None:
        raise AppError("required_field", "Indica el kilometraje.", {"field": "odometer_km"})
    if body.odometer_km is not None:
        if body.odometer_km < resource.odometer_km:
            raise AppError(
                "odometer_backwards",
                f"El kilometraje no puede ser menor que el registrado ({resource.odometer_km} km).",
            )
        resource.odometer_km = body.odometer_km
    log = _log(ctx, resource, body.kind, body.message, body.odometer_km)
    emit(ctx.db, Event("resource.updated", {"id": resource.id}, (P.RESOURCES_READ,)))
    await ctx.commit()
    return LogOut.model_validate(log)
