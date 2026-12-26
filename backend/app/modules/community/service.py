"""Requests from neighbours: registration, referral, resolution."""

import uuid
from datetime import date
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.core.context import Context
from app.core.db import utcnow
from app.core.errors import AppError, Conflict
from app.core.events import Event, emit
from app.core.permissions import Permission
from app.modules.community.models import (
    CLOSED,
    TRANSITIONS,
    CommunityOrganization,
    CommunityRequest,
    CommunityRequestEvent,
    Department,
    RequestCounter,
    RequestStatus,
)
from app.modules.community.schemas import RequestInput, RequestStatusChange, RequestUpdate
from app.modules.geo.models import Sector
from app.modules.identity.models import Organization
from app.modules.incidents.service import next_number


def announce(ctx: Context) -> None:
    emit(ctx.db, Event("community.updated", permissions=(Permission.COMMUNITY_READ,)))


async def today(ctx: Context) -> date:
    """The current day where the municipality is, not where the server is."""
    timezone = await ctx.db.scalar(
        select(Organization.timezone).where(Organization.id == ctx.org_id)
    )
    return utcnow().astimezone(ZoneInfo(timezone or "UTC")).date()


async def check_references(
    ctx: Context, sector_id: uuid.UUID | None, organization_id: uuid.UUID | None = None
) -> None:
    if sector_id:
        await ctx.load(Sector, sector_id)
    if organization_id:
        await ctx.load(CommunityOrganization, organization_id)


async def active_department(ctx: Context, department_id: uuid.UUID) -> Department:
    department = await ctx.load(Department, department_id)
    if not department.is_active:
        raise AppError("inactive_department", f"{department.name} ya no recibe derivaciones.")
    return department


def add_event(
    ctx: Context, request: CommunityRequest, kind: str, message: str | None = None, **details: Any
) -> None:
    ctx.db.add(
        CommunityRequestEvent(
            organization_id=ctx.org_id,
            request_id=request.id,
            actor_name=ctx.user.full_name,
            kind=kind,
            message=message,
            details=details,
        )
    )


async def locked(ctx: Context, request_id: uuid.UUID, version: int) -> CommunityRequest:
    request = await ctx.load(CommunityRequest, request_id, lock=True)
    if request.version != version:
        raise Conflict(
            "stale_version",
            "Otra persona modificó esta solicitud. Revisa los cambios y vuelve a intentarlo.",
            {"current_version": request.version},
        )
    return request


async def create_request(ctx: Context, body: RequestInput) -> CommunityRequest:
    await check_references(ctx, body.sector_id, body.community_organization_id)
    year, number = await next_number(ctx, RequestCounter)
    request = CommunityRequest(
        organization_id=ctx.org_id, code=f"SOL-{year}-{number:05d}", **body.model_dump()
    )
    ctx.db.add(request)
    await ctx.db.flush()
    add_event(ctx, request, "created")
    ctx.audit("community_request.created", "community_request", request.id, code=request.code)
    announce(ctx)
    await ctx.commit()
    return request


async def update_request(ctx: Context, request_id: uuid.UUID, body: RequestUpdate) -> None:
    request = await locked(ctx, request_id, body.version)
    if request.status in CLOSED:
        raise Conflict("request_closed", "Reabre la solicitud antes de modificarla.")
    await check_references(ctx, body.sector_id, body.community_organization_id)
    values = body.model_dump(exclude={"version"})
    changed = [name for name, value in values.items() if getattr(request, name) != value]
    if not changed:
        return
    for name in changed:
        setattr(request, name, values[name])
    request.version += 1
    add_event(ctx, request, "updated", fields=changed)
    ctx.audit("community_request.updated", "community_request", request.id, fields=changed)
    announce(ctx)
    await ctx.commit()


async def change_status(ctx: Context, request_id: uuid.UUID, body: RequestStatusChange) -> None:
    request = await locked(ctx, request_id, body.version)
    if body.status not in TRANSITIONS[request.status]:
        raise Conflict("invalid_transition", "La solicitud no puede pasar a ese estado.")
    details: dict[str, Any] = {"from": request.status, "to": body.status}
    if body.status == RequestStatus.REFERRED:
        if body.department_id is None:
            raise AppError("department_required", "Elige el departamento que recibirá el caso.")
        if body.department_id == request.department_id and request.status == body.status:
            raise Conflict("same_department", "La solicitud ya está en ese departamento.")
        department = await active_department(ctx, body.department_id)
        request.department_id = department.id
        details["department"] = department.name
    elif body.department_id is not None:
        raise AppError("unexpected_department", "Solo una derivación cambia el departamento.")
    if body.status in CLOSED:
        if not body.message:
            raise AppError("message_required", "Explica el resultado para cerrar la solicitud.")
        request.closed_at, request.resolution = utcnow(), body.message
    elif request.status in CLOSED:
        # The earlier result stays in the history.
        request.closed_at = request.resolution = request.satisfaction = None
    request.status = body.status
    request.version += 1
    add_event(ctx, request, "status_changed", body.message, **details)
    ctx.audit(
        "community_request.status_changed", "community_request", request.id, to=body.status.value
    )
    announce(ctx)
    await ctx.commit()


async def rate(ctx: Context, request_id: uuid.UUID, version: int, score: int) -> None:
    request = await locked(ctx, request_id, version)
    if request.status != RequestStatus.RESOLVED:
        raise Conflict("not_resolved", "Solo se evalúan solicitudes resueltas.")
    request.satisfaction = score
    request.version += 1
    add_event(ctx, request, "rated", score=score)
    ctx.audit("community_request.rated", "community_request", request.id, score=score)
    announce(ctx)
    await ctx.commit()
