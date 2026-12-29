import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, and_, case, exists, func, or_, select
from sqlalchemy.dialects.postgresql import insert

from app.core.context import Context
from app.core.db import utcnow
from app.core.errors import AppError, Conflict, NotFound
from app.core.events import INCIDENT_READERS, Event, emit
from app.core.permissions import Permission
from app.core.schemas import Point
from app.modules.dispatch.models import ACTIVE_ASSIGNMENTS, Assignment, AssignmentStatus
from app.modules.geo.models import Sector
from app.modules.identity.models import Organization, User
from app.modules.incidents.models import (
    FINAL_STATUSES,
    OPEN_STATUSES,
    TRANSITIONS,
    Incident,
    IncidentAttachment,
    IncidentCategory,
    IncidentCounter,
    IncidentEvent,
    IncidentStatus,
    Priority,
)
from app.modules.incidents.schemas import IncidentCreate, IncidentUpdate, StatusChange
from app.modules.notifications.models import NotificationKind
from app.modules.notifications.service import notify, users_with
from app.modules.resources.models import BUSY_STATUSES, Resource, ResourceStatus
from app.modules.shifts.models import Shift, StaffMember

PRIORITY_ORDER = case(
    {priority.value: position for position, priority in enumerate(Priority)},
    value=Incident.priority,
)


TIMELINE_LIMIT = 200


def point_expression(point: Point) -> Any:
    return func.ST_SetSRID(func.ST_MakePoint(point.lng, point.lat), 4326)


def crew_resources(user_id: uuid.UUID) -> Any:
    """Units whose current shift includes this user."""
    now = utcnow()
    return (
        select(Shift.resource_id)
        .join(StaffMember, StaffMember.id == Shift.staff_id)
        .where(
            StaffMember.user_id == user_id,
            Shift.resource_id.is_not(None),
            Shift.starts_at <= now,
            Shift.ends_at > now,
        )
    )


def visible(ctx: Context) -> ColumnElement[bool]:
    """Every incident query goes through here: tenant first, then the role's reach."""
    in_tenant = Incident.organization_id == ctx.org_id
    if ctx.can(Permission.INCIDENTS_READ):
        return in_tenant
    ctx.ensure(Permission.INCIDENTS_READ_ASSIGNED)
    assigned_to_crew = exists().where(
        Assignment.incident_id == Incident.id,
        Assignment.status.in_(ACTIVE_ASSIGNMENTS),
        Assignment.resource_id.in_(crew_resources(ctx.user.id)),
    )
    return and_(in_tenant, or_(assigned_to_crew, Incident.assignee_id == ctx.user.id))


async def get_incident(ctx: Context, incident_id: uuid.UUID, *, lock: bool = False) -> Incident:
    query = (
        select(Incident)
        .where(Incident.id == incident_id, visible(ctx))
        .execution_options(populate_existing=True)
    )
    if lock:
        query = query.with_for_update(of=Incident)
    incident = (await ctx.db.execute(query)).scalar_one_or_none()
    if incident is None:
        raise NotFound("El incidente no existe o no tienes acceso a él.")
    return incident


@dataclass
class IncidentFilter:
    q: str | None = None
    status: Sequence[IncidentStatus] = field(default_factory=tuple)
    priority: Sequence[Priority] = field(default_factory=tuple)
    category_id: uuid.UUID | None = None
    sector_id: uuid.UUID | None = None
    date_from: datetime | None = None
    date_to: datetime | None = None
    open_only: bool = False

    def conditions(self) -> list[ColumnElement[bool]]:
        result: list[ColumnElement[bool]] = []
        if self.q:
            term = self.q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            result.append(
                or_(
                    *(
                        column.ilike(f"%{term}%", escape="\\")
                        for column in (Incident.code, Incident.description, Incident.address)
                    )
                )
            )
        if self.status:
            result.append(Incident.status.in_(self.status))
        if self.open_only:
            result.append(Incident.status.in_(OPEN_STATUSES))
        if self.priority:
            result.append(Incident.priority.in_(self.priority))
        if self.category_id:
            result.append(Incident.category_id == self.category_id)
        if self.sector_id:
            result.append(Incident.sector_id == self.sector_id)
        if self.date_from:
            result.append(Incident.reported_at >= self.date_from)
        if self.date_to:
            result.append(Incident.reported_at < self.date_to)
        return result


def add_event(
    ctx: Context, incident: Incident, kind: str, message: str | None = None, **details: Any
) -> None:
    ctx.db.add(
        IncidentEvent(
            organization_id=ctx.org_id,
            incident_id=incident.id,
            actor_id=ctx.user.id,
            actor_name=ctx.user.full_name,
            kind=kind,
            message=message,
            details=details,
        )
    )


def announce(ctx: Context, incident: Incident, kind: str = "incident.updated") -> None:
    emit(ctx.db, Event(kind, {"id": incident.id}, permissions=INCIDENT_READERS))


def touch(incident: Incident) -> None:
    incident.version += 1
    incident.updated_at = utcnow()


def check_version(incident: Incident, version: int) -> None:
    if incident.version != version:
        raise Conflict(
            "stale_version",
            "Otra persona modificó este incidente. Revisa los cambios y vuelve a intentarlo.",
            {"current_version": incident.version},
        )


async def next_number(ctx: Context, counter: type[Any]) -> tuple[int, int]:
    """The current year and the next number in it, from a per-organization counter table."""
    timezone = await ctx.db.scalar(
        select(Organization.timezone).where(Organization.id == ctx.org_id)
    )
    year = utcnow().astimezone(ZoneInfo(timezone or "UTC")).year
    statement = insert(counter).values(organization_id=ctx.org_id, year=year, last=1)
    number = await ctx.db.scalar(
        statement.on_conflict_do_update(
            index_elements=["organization_id", "year"], set_={"last": counter.last + 1}
        ).returning(counter.last)
    )
    return year, int(number)


async def _sector_at(ctx: Context, point: Point) -> uuid.UUID | None:
    return await ctx.db.scalar(
        select(Sector.id)
        .where(
            Sector.organization_id == ctx.org_id,
            Sector.is_active,
            func.ST_Covers(Sector.geom, point_expression(point)),
        )
        .order_by(Sector.code)
        .limit(1)
    )


async def _category(
    ctx: Context, category_id: uuid.UUID, subcategory_id: uuid.UUID | None
) -> IncidentCategory:
    category = await ctx.load(IncidentCategory, category_id)
    if category.parent_id is not None or not category.is_active:
        raise AppError("invalid_category", "La categoría no está disponible.")
    if subcategory_id is not None:
        subcategory = await ctx.load(IncidentCategory, subcategory_id)
        if subcategory.parent_id != category.id:
            raise AppError("invalid_subcategory", "La subcategoría no pertenece a la categoría.")
    return category


async def _next_code(ctx: Context) -> str:
    year, number = await next_number(ctx, IncidentCounter)
    return f"INC-{year}-{number:06d}"


async def create_incident(ctx: Context, body: IncidentCreate) -> Incident:
    category = await _category(ctx, body.category_id, body.subcategory_id)
    if body.reported_at and body.reported_at > utcnow():
        raise AppError("future_date", "La fecha del incidente no puede estar en el futuro.")
    incident = Incident(
        organization_id=ctx.org_id,
        code=await _next_code(ctx),
        category_id=category.id,
        subcategory_id=body.subcategory_id,
        priority=body.priority or category.default_priority,
        source=body.source,
        description=body.description,
        address=body.address,
        location=point_expression(body.location),
        sector_id=await _sector_at(ctx, body.location),
        created_by_id=ctx.user.id,
        reported_at=body.reported_at or utcnow(),
    )
    ctx.db.add(incident)
    await ctx.db.flush()
    add_event(ctx, incident, "created")
    ctx.audit("incident.created", "incident", incident.id, code=incident.code)
    announce(ctx, incident, "incident.created")
    if incident.priority == Priority.CRITICAL:
        await notify(
            ctx,
            await users_with(ctx, Permission.DISPATCH_MANAGE),
            NotificationKind.CRITICAL_INCIDENT,
            f"Incidente crítico {incident.code}",
            body=f"{category.name}. {incident.address or 'Sin dirección'}",
            incident=incident,
        )
    await ctx.commit()
    return incident


async def update_incident(ctx: Context, incident_id: uuid.UUID, body: IncidentUpdate) -> Incident:
    incident = await get_incident(ctx, incident_id, lock=True)
    check_version(incident, body.version)
    if not incident.is_open:
        raise Conflict("incident_closed", "Reabre el incidente antes de modificarlo.")
    given = body.model_fields_set - {"version"}
    for required in ("category_id", "priority", "description", "location"):
        if required in given and getattr(body, required) is None:
            raise AppError("required_field", "Falta un dato obligatorio.", {"field": required})

    changes: dict[str, Any] = {}
    if given & {"category_id", "subcategory_id"}:
        category_id = body.category_id or incident.category_id
        subcategory_id = (
            body.subcategory_id
            if "subcategory_id" in given
            # Changing the category drops a subcategory that belonged to the old one.
            else (incident.subcategory_id if category_id == incident.category_id else None)
        )
        category = await _category(ctx, category_id, subcategory_id)
        if category_id != incident.category_id:
            changes["category"] = [incident.category.name, category.name]
        elif subcategory_id != incident.subcategory_id:
            changes["subcategory"] = True
        incident.category_id, incident.subcategory_id = category_id, subcategory_id
    for name in ("priority", "description", "address"):
        if name in given and getattr(body, name) != getattr(incident, name):
            changes[name] = [getattr(incident, name), getattr(body, name)]
            setattr(incident, name, getattr(body, name))
    if body.location is not None:
        changes["location"] = [
            {"lng": incident.lng, "lat": incident.lat},
            body.location.model_dump(),
        ]
        incident.location = point_expression(body.location)
        incident.sector_id = await _sector_at(ctx, body.location)
    if "assignee_id" in given and body.assignee_id != incident.assignee_id:
        assignee = None
        if body.assignee_id is not None:
            assignee = await ctx.db.scalar(
                select(User).where(
                    User.id == body.assignee_id,
                    User.organization_id == ctx.org_id,
                    User.is_active,
                )
            )
            if assignee is None:
                raise NotFound("La persona responsable no existe.")
        previous = incident.assignee.full_name if incident.assignee else None
        changes["assignee"] = [previous, assignee.full_name if assignee else None]
        incident.assignee_id = body.assignee_id

    if changes:
        touch(incident)
        add_event(ctx, incident, "updated", **changes)
        ctx.audit("incident.updated", "incident", incident.id, fields=sorted(changes))
        announce(ctx, incident)
    await ctx.commit()
    return incident


async def _release_units(ctx: Context, incident: Incident) -> None:
    assignments = await ctx.db.scalars(
        select(Assignment)
        .where(Assignment.incident_id == incident.id, Assignment.ended_at.is_(None))
        .with_for_update(of=Assignment)
    )
    for assignment in assignments.all():
        arrived = assignment.status == AssignmentStatus.ON_SCENE
        assignment.status = AssignmentStatus.COMPLETED if arrived else AssignmentStatus.RELEASED
        assignment.ended_at = utcnow()
        resource = await ctx.load(Resource, assignment.resource_id, lock=True)
        if resource.status in BUSY_STATUSES:
            resource.status = ResourceStatus.AVAILABLE
        add_event(ctx, incident, f"unit_{assignment.status}", resource=resource.code)
        emit(
            ctx.db,
            Event("resource.updated", {"id": resource.id}, (Permission.RESOURCES_READ,)),
        )


async def change_status(ctx: Context, incident_id: uuid.UUID, body: StatusChange) -> Incident:
    incident = await get_incident(ctx, incident_id, lock=True)
    check_version(incident, body.version)
    previous, target = IncidentStatus(incident.status), body.status
    if target not in TRANSITIONS[previous]:
        raise Conflict(
            "invalid_transition",
            "El incidente no puede pasar a ese estado desde el estado actual.",
            {"from": previous, "to": target},
        )
    closing, reopening = target in FINAL_STATUSES, previous in FINAL_STATUSES
    if closing or reopening:
        ctx.ensure(Permission.INCIDENTS_CLOSE)
        if not body.reason:
            raise AppError("reason_required", "Indica el motivo.", {"field": "reason"})

    now = utcnow()
    incident.status = target
    if closing:
        incident.closed_at, incident.closure_reason = now, body.reason
        await _release_units(ctx, incident)
    elif reopening:
        incident.closed_at = incident.closure_reason = None
    elif target == IncidentStatus.IN_PROGRESS:
        incident.attended_at = incident.attended_at or now
    touch(incident)
    add_event(ctx, incident, "status_changed", body.reason, **{"from": previous, "to": target})
    ctx.audit(
        "incident.status_changed", "incident", incident.id, **{"from": previous, "to": target}
    )
    announce(ctx, incident)
    if closing and incident.assignee_id:
        await notify(
            ctx,
            [incident.assignee_id],
            NotificationKind.INCIDENT_CLOSED,
            f"Se cerró {incident.code}",
            body=body.reason,
            incident=incident,
        )
    await ctx.commit()
    return incident


async def detail(ctx: Context, incident_id: uuid.UUID) -> dict[str, Any]:
    incident = await get_incident(ctx, incident_id)
    assignments = await ctx.db.scalars(
        select(Assignment)
        .where(Assignment.incident_id == incident.id)
        .order_by(Assignment.created_at.desc())
    )
    timeline = await ctx.db.scalars(
        select(IncidentEvent)
        .where(IncidentEvent.incident_id == incident.id)
        .order_by(IncidentEvent.created_at.desc())
        .limit(TIMELINE_LIMIT)
    )
    attachments = await ctx.db.scalars(
        select(IncidentAttachment)
        .where(IncidentAttachment.incident_id == incident.id)
        .order_by(IncidentAttachment.created_at)
    )
    allowed: list[IncidentStatus] = []
    if ctx.can(Permission.INCIDENTS_UPDATE):
        can_close = ctx.can(Permission.INCIDENTS_CLOSE)
        allowed = [
            status
            for status in IncidentStatus
            if status in TRANSITIONS[IncidentStatus(incident.status)]
            and (can_close or (incident.is_open and status not in FINAL_STATUSES))
        ]
    return {
        "incident": incident,
        "allowed_statuses": allowed,
        "assignments": assignments.all(),
        "timeline": timeline.all(),
        "attachments": attachments.all(),
    }


async def active_resource_codes(
    ctx: Context, incident_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, list[str]]:
    rows = await ctx.db.execute(
        select(Assignment.incident_id, Resource.code)
        .join(Resource, Resource.id == Assignment.resource_id)
        .where(Assignment.incident_id.in_(incident_ids), Assignment.ended_at.is_(None))
        .order_by(Resource.code)
    )
    result: dict[uuid.UUID, list[str]] = {}
    for incident_id, code in rows:
        result.setdefault(incident_id, []).append(code)
    return result
