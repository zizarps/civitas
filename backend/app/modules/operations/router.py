import uuid
from datetime import datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from redis.exceptions import RedisError
from sqlalchemy import func, select, text

from app.core.context import Context, require
from app.core.db import utcnow
from app.core.permissions import Permission as P
from app.core.redis import get_redis
from app.core.schemas import Schema
from app.modules.dispatch.models import Assignment, AssignmentStatus
from app.modules.incidents.models import (
    OPEN_STATUSES,
    Incident,
    IncidentEvent,
    IncidentStatus,
    Priority,
)
from app.modules.resources.models import Resource
from app.modules.shifts.models import Shift

router = APIRouter(prefix="/operations", tags=["operations"])
CanOperate = Annotated[Context, Depends(require(P.OPERATIONS_READ))]

# How long an incident may wait for a unit before it raises an alert.
MAX_WAIT = {
    Priority.CRITICAL: timedelta(minutes=3),
    Priority.HIGH: timedelta(minutes=10),
    Priority.MEDIUM: timedelta(minutes=30),
}
MAX_ACKNOWLEDGE = timedelta(minutes=5)


class Alert(Schema):
    kind: Literal["waiting", "unacknowledged"]
    incident_id: uuid.UUID
    incident_code: str
    title: str
    address: str | None
    priority: Priority
    since: datetime
    resource_code: str | None = None


class Overview(Schema):
    open_incidents: int
    unassigned: int
    by_priority: dict[Priority, int]
    resources: dict[str, int]
    staff_on_duty: int
    units_crewed: int
    alerts: list[Alert]


class Activity(Schema):
    id: uuid.UUID
    incident_id: uuid.UUID
    incident_code: str
    title: str
    address: str | None
    kind: str
    actor_name: str
    message: str | None
    details: dict[str, object]
    created_at: datetime


class Health(Schema):
    database: bool
    realtime: bool


@router.get("/overview")
async def overview(ctx: CanOperate) -> Overview:
    now = utcnow()
    mine = Incident.organization_id == ctx.org_id
    by_priority: dict[Priority, int] = dict.fromkeys(Priority, 0)
    for priority, count in await ctx.db.execute(
        select(Incident.priority, func.count())
        .where(mine, Incident.status.in_(OPEN_STATUSES))
        .group_by(Incident.priority)
    ):
        by_priority[Priority(priority)] = count
    waiting = (
        await ctx.db.scalars(
            select(Incident)
            .where(mine, Incident.status.in_((IncidentStatus.RECEIVED, IncidentStatus.PENDING)))
            .order_by(Incident.reported_at)
        )
    ).all()
    resources: dict[str, int] = {}
    for status, count in await ctx.db.execute(
        select(Resource.status, func.count())
        .where(Resource.organization_id == ctx.org_id)
        .group_by(Resource.status)
    ):
        resources[status] = count
    on_duty = (
        await ctx.db.execute(
            select(
                func.count(Shift.staff_id.distinct()), func.count(Shift.resource_id.distinct())
            ).where(
                Shift.organization_id == ctx.org_id, Shift.starts_at <= now, Shift.ends_at > now
            )
        )
    ).one()
    alerts = [
        Alert(
            kind="waiting",
            incident_id=row.id,
            incident_code=row.code,
            title=row.title,
            address=row.address,
            priority=row.priority,
            since=row.reported_at,
        )
        for row in waiting
        if row.priority in MAX_WAIT and now - row.reported_at > MAX_WAIT[row.priority]
    ]
    for incident, since, resource_code in await ctx.db.execute(
        select(Incident, Assignment.created_at, Resource.code)
        .join(Assignment, Assignment.incident_id == Incident.id)
        .join(Resource, Resource.id == Assignment.resource_id)
        .where(
            mine,
            Assignment.status == AssignmentStatus.PENDING,
            Assignment.created_at < now - MAX_ACKNOWLEDGE,
        )
    ):
        alerts.append(
            Alert(
                kind="unacknowledged",
                incident_id=incident.id,
                incident_code=incident.code,
                title=incident.title,
                address=incident.address,
                priority=incident.priority,
                since=since,
                resource_code=resource_code,
            )
        )
    order = list(Priority)
    alerts.sort(key=lambda alert: (order.index(alert.priority), alert.since))
    return Overview(
        open_incidents=sum(by_priority.values()),
        unassigned=len(waiting),
        by_priority=by_priority,
        resources=resources,
        staff_on_duty=on_duty[0],
        units_crewed=on_duty[1],
        alerts=alerts,
    )


@router.get("/activity")
async def activity(ctx: CanOperate) -> list[Activity]:
    rows = await ctx.db.execute(
        select(IncidentEvent, Incident)
        .join(Incident, Incident.id == IncidentEvent.incident_id)
        .where(IncidentEvent.organization_id == ctx.org_id)
        .order_by(IncidentEvent.created_at.desc())
        .limit(40)
    )
    return [
        Activity(
            id=event.id,
            incident_id=event.incident_id,
            incident_code=incident.code,
            title=incident.title,
            address=incident.address,
            kind=event.kind,
            actor_name=event.actor_name,
            message=event.message,
            details=event.details,
            created_at=event.created_at,
        )
        for event, incident in rows
    ]


@router.get("/health")
async def health(ctx: CanOperate) -> Health:
    await ctx.db.execute(text("SELECT 1"))
    try:
        realtime = bool(await get_redis().ping())
    except RedisError:
        realtime = False
    return Health(database=True, realtime=realtime)
