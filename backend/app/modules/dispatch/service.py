import uuid
from typing import Any

from geoalchemy2 import Geography
from sqlalchemy import cast, func, select

from app.core.context import Context
from app.core.db import utcnow
from app.core.errors import Conflict, Forbidden
from app.core.events import INCIDENT_READERS, Event, emit
from app.core.permissions import Permission
from app.modules.dispatch.models import NEXT_STATUSES, Assignment, AssignmentStatus
from app.modules.incidents.models import Incident, IncidentStatus
from app.modules.incidents.service import (
    add_event,
    announce,
    crew_resources,
    get_incident,
    touch,
)
from app.modules.notifications.models import NotificationKind
from app.modules.notifications.service import notify
from app.modules.resources.models import BUSY_STATUSES, Resource, ResourceStatus
from app.modules.shifts.models import Shift, StaffMember

# Lock order is always incident, then resource, so concurrent dispatches cannot deadlock.


async def candidates(ctx: Context, incident_id: uuid.UUID) -> list[tuple[Resource, float | None]]:
    """Available units by straight-line distance. It informs the operator; it never assigns."""
    incident = await get_incident(ctx, incident_id)
    origin = (
        select(cast(Incident.location, Geography))
        .where(Incident.id == incident.id)
        .scalar_subquery()
    )
    distance = func.ST_Distance(cast(Resource.location, Geography), origin)
    rows = await ctx.db.execute(
        select(Resource, distance)
        .where(Resource.organization_id == ctx.org_id, Resource.status == ResourceStatus.AVAILABLE)
        .order_by(distance.asc().nulls_last(), Resource.code)
    )
    return [(resource, metres) for resource, metres in rows.all()]


async def _crew_user_ids(ctx: Context, resource_id: uuid.UUID) -> list[uuid.UUID]:
    now = utcnow()
    rows = await ctx.db.scalars(
        select(StaffMember.user_id)
        .join(Shift, Shift.staff_id == StaffMember.id)
        .where(
            Shift.resource_id == resource_id,
            Shift.starts_at <= now,
            Shift.ends_at > now,
            StaffMember.user_id.is_not(None),
        )
    )
    return [user_id for user_id in rows if user_id is not None]


def _announce_resource(ctx: Context, resource: Resource) -> None:
    emit(ctx.db, Event("resource.updated", {"id": resource.id}, (Permission.RESOURCES_READ,)))


async def _assign(
    ctx: Context, incident: Incident, resource_id: uuid.UUID, notes: str | None
) -> Assignment:
    if not incident.is_open:
        raise Conflict("incident_closed", "El incidente ya está cerrado.")
    resource = await ctx.load(Resource, resource_id, lock=True)
    if resource.status != ResourceStatus.AVAILABLE:
        raise Conflict(
            "resource_unavailable",
            f"{resource.code} ya no está disponible.",
            {"status": resource.status},
        )
    assignment = Assignment(
        organization_id=ctx.org_id,
        incident_id=incident.id,
        resource_id=resource.id,
        assigned_by_name=ctx.user.full_name,
        notes=notes,
    )
    ctx.db.add(assignment)
    resource.status = ResourceStatus.ASSIGNED
    if incident.status != IncidentStatus.IN_PROGRESS:
        incident.status = IncidentStatus.ASSIGNED
    incident.assigned_at = incident.assigned_at or utcnow()
    touch(incident)
    add_event(ctx, incident, "unit_assigned", notes, resource=resource.code)
    ctx.audit("dispatch.assigned", "incident", incident.id, resource=resource.code)
    announce(ctx, incident)
    _announce_resource(ctx, resource)
    await notify(
        ctx,
        await _crew_user_ids(ctx, resource.id),
        NotificationKind.ASSIGNMENT,
        f"{resource.code} asignado a {incident.code}",
        body=incident.address,
        incident=incident,
    )
    return assignment


async def _finish(
    ctx: Context,
    incident: Incident,
    assignment: Assignment,
    status: AssignmentStatus,
    notes: str | None,
) -> None:
    resource = await ctx.load(Resource, assignment.resource_id, lock=True)
    assignment.status = status
    assignment.ended_at = utcnow()
    if resource.status in BUSY_STATUSES:
        resource.status = ResourceStatus.AVAILABLE
    _announce_resource(ctx, resource)
    add_event(ctx, incident, f"unit_{status}", notes, resource=resource.code)
    await ctx.db.flush()
    remaining = await ctx.db.scalar(
        select(func.count()).where(
            Assignment.incident_id == incident.id, Assignment.ended_at.is_(None)
        )
    )
    # Nobody arrived and nobody is coming: the incident goes back to the queue.
    if not remaining and incident.status == IncidentStatus.ASSIGNED:
        incident.status = IncidentStatus.PENDING


async def assign(
    ctx: Context, incident_id: uuid.UUID, resource_id: uuid.UUID, notes: str | None
) -> None:
    incident = await get_incident(ctx, incident_id, lock=True)
    await _assign(ctx, incident, resource_id, notes)
    await ctx.commit()


async def _lock_assignment(ctx: Context, assignment_id: uuid.UUID) -> tuple[Incident, Assignment]:
    found = await ctx.load(Assignment, assignment_id)
    incident = await get_incident(ctx, found.incident_id, lock=True)
    return incident, await ctx.load(Assignment, assignment_id, lock=True)


async def advance(
    ctx: Context, assignment_id: uuid.UUID, status: AssignmentStatus, notes: str | None
) -> uuid.UUID:
    incident, assignment = await _lock_assignment(ctx, assignment_id)
    if not ctx.can(Permission.DISPATCH_MANAGE):
        mine = (await ctx.db.scalars(crew_resources(ctx.user.id))).all()
        if assignment.resource_id not in mine:
            raise Forbidden("not_your_unit", "Solo puedes informar el avance de tu unidad.")
        if status == AssignmentStatus.RELEASED:
            raise Forbidden("forbidden", "Pide al centro de operaciones que libere la unidad.")
    if status not in NEXT_STATUSES[AssignmentStatus(assignment.status)]:
        raise Conflict(
            "invalid_transition",
            "La asignación no puede pasar a ese estado.",
            {"from": assignment.status, "to": status},
        )
    now = utcnow()
    if status in (AssignmentStatus.COMPLETED, AssignmentStatus.RELEASED):
        await _finish(ctx, incident, assignment, status, notes)
    else:
        assignment.status = status
        assignment.acknowledged_at = assignment.acknowledged_at or now
        if status == AssignmentStatus.ON_SCENE:
            assignment.arrived_at = now
            resource = await ctx.load(Resource, assignment.resource_id, lock=True)
            resource.status = ResourceStatus.ON_SCENE
            _announce_resource(ctx, resource)
            incident.status = IncidentStatus.IN_PROGRESS
            incident.attended_at = incident.attended_at or now
        add_event(ctx, incident, f"unit_{status}", notes, resource=assignment.resource.code)
    touch(incident)
    ctx.audit(f"dispatch.{status}", "incident", incident.id, resource=assignment.resource.code)
    emit(ctx.db, Event("incident.updated", {"id": incident.id}, permissions=INCIDENT_READERS))
    await ctx.commit()
    return incident.id


async def reassign(
    ctx: Context, assignment_id: uuid.UUID, resource_id: uuid.UUID, reason: str
) -> uuid.UUID:
    """Release one unit and assign another in a single transaction."""
    incident, assignment = await _lock_assignment(ctx, assignment_id)
    if assignment.ended_at is not None:
        raise Conflict("assignment_ended", "La asignación ya terminó.")
    # Assign first: if the new unit is gone, the current one stays.
    await _assign(ctx, incident, resource_id, reason)
    await _finish(ctx, incident, assignment, AssignmentStatus.RELEASED, reason)
    await ctx.commit()
    return incident.id


def candidate_out(resource: Resource, metres: float | None) -> dict[str, Any]:
    return {
        "id": resource.id,
        "code": resource.code,
        "name": resource.name,
        "kind": resource.kind,
        "sector": resource.sector.name if resource.sector else None,
        "distance_m": round(metres) if metres is not None else None,
    }
