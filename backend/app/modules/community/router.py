import uuid
from collections.abc import Sequence
from datetime import timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.exc import IntegrityError

from app.core.context import Context, require
from app.core.db import utcnow
from app.core.errors import AppError, Conflict
from app.core.permissions import Permission as P
from app.core.schemas import Page, Paging, paging
from app.modules.community import service
from app.modules.community.models import (
    CLOSED,
    TRANSITIONS,
    Commitment,
    CommunityOrganization,
    CommunityRequest,
    CommunityRequestEvent,
    Department,
    InfrastructureTopic,
    Meeting,
    RequestKind,
    RequestStatus,
)
from app.modules.community.schemas import (
    CommitmentCreate,
    CommitmentOut,
    CommitmentUpdate,
    CommunityOrganizationInput,
    CommunityOrganizationOut,
    CommunitySummary,
    DepartmentCreate,
    DepartmentOut,
    DepartmentUpdate,
    MeetingInput,
    MeetingOut,
    RecurringProblem,
    RequestDetail,
    RequestEventOut,
    RequestInput,
    RequestNote,
    RequestOut,
    RequestStatusChange,
    RequestUpdate,
    SatisfactionInput,
)
from app.modules.geo.models import Sector
from app.modules.incidents.schemas import Ref

router = APIRouter(prefix="/community", tags=["community"])

CanRead = Annotated[Context, Depends(require(P.COMMUNITY_READ))]
CanManage = Annotated[Context, Depends(require(P.COMMUNITY_MANAGE))]

RECURRING_FROM = 3
RECENT = timedelta(days=90)


async def _flush_unique(ctx: Context, message: str) -> None:
    try:
        await ctx.db.flush()
    except IntegrityError as error:
        if "uq_" in str(error.orig):
            raise Conflict("duplicate_name", message, {"field": "name"}) from error
        raise


@router.get("/summary")
async def community_summary(ctx: CanRead) -> CommunitySummary:
    in_town = CommunityRequest.organization_id == ctx.org_id
    is_open = CommunityRequest.status.not_in(CLOSED)
    recent = CommunityRequest.closed_at >= utcnow() - RECENT
    requests = (
        await ctx.db.execute(
            select(
                func.count().filter(is_open),
                func.count().filter(CommunityRequest.status == RequestStatus.RECEIVED),
                func.avg(CommunityRequest.satisfaction).filter(recent),
                func.count(CommunityRequest.satisfaction).filter(recent),
            ).where(in_town)
        )
    ).one()
    pending, overdue = (
        await ctx.db.execute(
            select(
                func.count(),
                func.count().filter(Commitment.due_on < await service.today(ctx)),
            ).where(Commitment.organization_id == ctx.org_id, Commitment.completed_at.is_(None))
        )
    ).one()
    meetings = await ctx.db.scalar(
        select(func.count()).where(
            Meeting.organization_id == ctx.org_id,
            Meeting.starts_at > utcnow(),
            Meeting.is_cancelled.is_(False),
        )
    )
    return CommunitySummary(
        open_requests=requests[0],
        unreferred_requests=requests[1],
        satisfaction=None if requests[2] is None else round(float(requests[2]), 1),
        satisfaction_answers=requests[3],
        pending_commitments=pending,
        overdue_commitments=overdue,
        upcoming_meetings=meetings or 0,
    )


# Departments


@router.get("/departments")
async def list_departments(ctx: CanRead) -> list[DepartmentOut]:
    rows = await ctx.db.scalars(
        select(Department).where(Department.organization_id == ctx.org_id).order_by(Department.name)
    )
    return [DepartmentOut.model_validate(row) for row in rows]


@router.post("/departments", status_code=201)
async def create_department(ctx: CanManage, body: DepartmentCreate) -> DepartmentOut:
    department = Department(organization_id=ctx.org_id, name=body.name)
    ctx.db.add(department)
    await _flush_unique(ctx, "Ya existe un departamento con ese nombre.")
    ctx.audit("department.created", "department", department.id, name=body.name)
    service.announce(ctx)
    await ctx.commit()
    return DepartmentOut.model_validate(department)


@router.patch("/departments/{department_id}")
async def update_department(
    ctx: CanManage, department_id: uuid.UUID, body: DepartmentUpdate
) -> DepartmentOut:
    department = await ctx.load(Department, department_id)
    changes = body.model_dump(exclude_unset=True, exclude_none=True)
    for name, value in changes.items():
        setattr(department, name, value)
    await _flush_unique(ctx, "Ya existe un departamento con ese nombre.")
    ctx.audit("department.updated", "department", department.id, fields=sorted(changes))
    service.announce(ctx)
    await ctx.commit()
    return DepartmentOut.model_validate(department)


# Organizations


@router.get("/organizations")
async def list_community_organizations(ctx: CanRead) -> list[CommunityOrganizationOut]:
    rows = await ctx.db.scalars(
        select(CommunityOrganization)
        .where(CommunityOrganization.organization_id == ctx.org_id)
        .order_by(CommunityOrganization.name)
    )
    return [CommunityOrganizationOut.model_validate(row) for row in rows]


async def _save_organization(
    ctx: Context, item: CommunityOrganization, action: str
) -> CommunityOrganizationOut:
    await _flush_unique(ctx, "Ya existe una organización con ese nombre.")
    ctx.audit(f"community_organization.{action}", "community_organization", item.id)
    service.announce(ctx)
    await ctx.commit()
    await ctx.db.refresh(item)
    return CommunityOrganizationOut.model_validate(item)


@router.post("/organizations", status_code=201)
async def create_community_organization(
    ctx: CanManage, body: CommunityOrganizationInput
) -> CommunityOrganizationOut:
    await service.check_references(ctx, body.sector_id)
    item = CommunityOrganization(organization_id=ctx.org_id, **body.model_dump())
    ctx.db.add(item)
    return await _save_organization(ctx, item, "created")


@router.put("/organizations/{item_id}")
async def update_community_organization(
    ctx: CanManage, item_id: uuid.UUID, body: CommunityOrganizationInput
) -> CommunityOrganizationOut:
    item = await ctx.load(CommunityOrganization, item_id)
    await service.check_references(ctx, body.sector_id)
    for name, value in body.model_dump().items():
        setattr(item, name, value)
    return await _save_organization(ctx, item, "updated")


# Requests


@router.get("/requests")
async def list_requests(
    ctx: CanRead,
    page: Annotated[Paging, Depends(paging)],
    q: Annotated[str | None, Query(max_length=100)] = None,
    status: Annotated[list[RequestStatus] | None, Query()] = None,
    kind: RequestKind | None = None,
    topic: InfrastructureTopic | None = None,
    sector_id: uuid.UUID | None = None,
    department_id: uuid.UUID | None = None,
    open_only: bool = False,
) -> Page[RequestOut]:
    R = CommunityRequest
    where: list[ColumnElement[bool]] = [R.organization_id == ctx.org_id]
    if q:
        term = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        columns = (R.code, R.subject, R.description, R.address)
        where.append(or_(*(column.ilike(term, escape="\\") for column in columns)))
    if status:
        where.append(R.status.in_(status))
    if open_only:
        where.append(R.status.not_in(CLOSED))
    for column, value in (
        (R.kind, kind),
        (R.topic, topic),
        (R.sector_id, sector_id),
        (R.department_id, department_id),
    ):
        if value is not None:
            where.append(column == value)
    total = await ctx.db.scalar(select(func.count()).select_from(R).where(*where)) or 0
    rows = await ctx.db.scalars(
        select(R)
        .where(*where)
        .order_by(R.created_at.desc(), R.id)
        .offset(page.offset)
        .limit(page.size)
    )
    items = [RequestOut.model_validate(row) for row in rows]
    return Page(items=items, total=total, page=page.page, size=page.size)


async def _detail(ctx: Context, request_id: uuid.UUID) -> RequestDetail:
    ctx.db.expire_all()
    request = await ctx.load(CommunityRequest, request_id)
    timeline = await ctx.db.scalars(
        select(CommunityRequestEvent)
        .where(
            CommunityRequestEvent.organization_id == ctx.org_id,
            CommunityRequestEvent.request_id == request_id,
        )
        .order_by(CommunityRequestEvent.created_at.desc(), CommunityRequestEvent.id.desc())
    )
    commitments = await _commitments(ctx, [Commitment.request_id == request_id])
    return RequestDetail(
        **RequestOut.model_validate(request).model_dump(),
        description=request.description,
        contact=request.contact,
        resolution=request.resolution,
        allowed_statuses=list(TRANSITIONS[request.status]) if ctx.can(P.COMMUNITY_MANAGE) else [],
        timeline=[RequestEventOut.model_validate(row) for row in timeline],
        commitments=commitments,
    )


@router.post("/requests", status_code=201)
async def create_request(ctx: CanManage, body: RequestInput) -> RequestDetail:
    request = await service.create_request(ctx, body)
    return await _detail(ctx, request.id)


@router.get("/requests/{request_id}")
async def get_request(ctx: CanRead, request_id: uuid.UUID) -> RequestDetail:
    return await _detail(ctx, request_id)


@router.put("/requests/{request_id}")
async def update_request(
    ctx: CanManage, request_id: uuid.UUID, body: RequestUpdate
) -> RequestDetail:
    await service.update_request(ctx, request_id, body)
    return await _detail(ctx, request_id)


@router.post("/requests/{request_id}/status")
async def change_request_status(
    ctx: CanManage, request_id: uuid.UUID, body: RequestStatusChange
) -> RequestDetail:
    await service.change_status(ctx, request_id, body)
    return await _detail(ctx, request_id)


@router.post("/requests/{request_id}/notes", status_code=201)
async def add_request_note(
    ctx: CanManage, request_id: uuid.UUID, body: RequestNote
) -> RequestDetail:
    request = await ctx.load(CommunityRequest, request_id)
    service.add_event(ctx, request, "note", body.message)
    service.announce(ctx)
    await ctx.commit()
    return await _detail(ctx, request_id)


@router.put("/requests/{request_id}/satisfaction")
async def rate_request(
    ctx: CanManage, request_id: uuid.UUID, body: SatisfactionInput
) -> RequestDetail:
    """The answer to an optional survey, entered by whoever contacted the neighbour."""
    await service.rate(ctx, request_id, body.version, body.score)
    return await _detail(ctx, request_id)


@router.get("/recurring")
async def recurring_problems(
    ctx: CanRead, days: Annotated[int, Query(ge=7, le=365)] = 90
) -> list[RecurringProblem]:
    """Infrastructure problems reported several times in the same sector."""
    R, total = CommunityRequest, func.count()
    rows = await ctx.db.execute(
        select(
            R.topic,
            Sector.id,
            Sector.name,
            total,
            func.count().filter(R.status.not_in(CLOSED)),
            func.max(R.created_at),
        )
        .outerjoin(Sector, Sector.id == R.sector_id)
        .where(
            R.organization_id == ctx.org_id,
            R.topic.is_not(None),
            R.status != RequestStatus.REJECTED,
            R.created_at >= utcnow() - timedelta(days=days),
        )
        .group_by(R.topic, Sector.id, Sector.name)
        .having(total >= RECURRING_FROM)
        .order_by(total.desc(), func.max(R.created_at).desc())
    )
    return [
        RecurringProblem(
            topic=topic,
            sector=Ref(id=sector_id, name=name) if sector_id else None,
            total=count,
            open=still_open,
            last_reported_at=last,
        )
        for topic, sector_id, name, count, still_open, last in rows
    ]


# Meetings


@router.get("/meetings")
async def list_meetings(
    ctx: CanRead, when: Literal["upcoming", "past"] = "upcoming"
) -> list[MeetingOut]:
    # A meeting still counts as upcoming while it is probably taking place.
    limit = utcnow() - timedelta(hours=2)
    query = select(Meeting).where(Meeting.organization_id == ctx.org_id)
    if when == "upcoming":
        query = query.where(Meeting.starts_at >= limit).order_by(Meeting.starts_at)
    else:
        query = query.where(Meeting.starts_at < limit).order_by(Meeting.starts_at.desc())
    rows = await ctx.db.scalars(query.limit(200))
    return [MeetingOut.model_validate(row) for row in rows]


async def _save_meeting(ctx: Context, meeting: Meeting, action: str) -> MeetingOut:
    await ctx.db.flush()
    ctx.audit(f"community_meeting.{action}", "community_meeting", meeting.id)
    service.announce(ctx)
    await ctx.commit()
    await ctx.db.refresh(meeting)
    return MeetingOut.model_validate(meeting)


async def _check_meeting(ctx: Context, body: MeetingInput) -> None:
    await service.check_references(ctx, body.sector_id, body.community_organization_id)
    if body.starts_at > utcnow() and (body.attendance is not None or body.minutes):
        raise AppError(
            "not_held_yet", "La asistencia y el acta se registran después de la reunión."
        )


@router.post("/meetings", status_code=201)
async def create_meeting(ctx: CanManage, body: MeetingInput) -> MeetingOut:
    await _check_meeting(ctx, body)
    meeting = Meeting(organization_id=ctx.org_id, **body.model_dump())
    ctx.db.add(meeting)
    return await _save_meeting(ctx, meeting, "created")


@router.put("/meetings/{meeting_id}")
async def update_meeting(ctx: CanManage, meeting_id: uuid.UUID, body: MeetingInput) -> MeetingOut:
    meeting = await ctx.load(Meeting, meeting_id, lock=True)
    await _check_meeting(ctx, body)
    for name, value in body.model_dump().items():
        setattr(meeting, name, value)
    return await _save_meeting(ctx, meeting, "updated")


# Commitments


async def _commitments(
    ctx: Context, where: Sequence[ColumnElement[bool]], *, newest: bool = False
) -> list[CommitmentOut]:
    order = Commitment.completed_at.desc() if newest else Commitment.due_on
    rows = await ctx.db.scalars(
        select(Commitment)
        .where(Commitment.organization_id == ctx.org_id, *where)
        .order_by(order, Commitment.id)
        .limit(200)
    )
    return [CommitmentOut.model_validate(row) for row in rows]


@router.get("/commitments")
async def list_commitments(
    ctx: CanRead, state: Literal["pending", "completed"] = "pending"
) -> list[CommitmentOut]:
    if state == "pending":
        return await _commitments(ctx, [Commitment.completed_at.is_(None)])
    return await _commitments(ctx, [Commitment.completed_at.is_not(None)], newest=True)


async def _save_commitment(ctx: Context, commitment: Commitment, action: str) -> CommitmentOut:
    await ctx.db.flush()
    ctx.audit(f"commitment.{action}", "commitment", commitment.id)
    service.announce(ctx)
    await ctx.commit()
    await ctx.db.refresh(commitment)
    return CommitmentOut.model_validate(commitment)


@router.post("/commitments", status_code=201)
async def create_commitment(ctx: CanManage, body: CommitmentCreate) -> CommitmentOut:
    await service.active_department(ctx, body.department_id)
    if body.meeting_id:
        await ctx.load(Meeting, body.meeting_id)
    if body.request_id:
        request = await ctx.load(CommunityRequest, body.request_id)
        service.add_event(
            ctx, request, "commitment", body.description, due_on=body.due_on.isoformat()
        )
    commitment = Commitment(organization_id=ctx.org_id, **body.model_dump())
    ctx.db.add(commitment)
    return await _save_commitment(ctx, commitment, "created")


@router.patch("/commitments/{commitment_id}")
async def update_commitment(
    ctx: CanManage, commitment_id: uuid.UUID, body: CommitmentUpdate
) -> CommitmentOut:
    commitment = await ctx.load(Commitment, commitment_id, lock=True)
    changes = body.model_dump(
        exclude_unset=True, exclude_none=True, exclude={"completed", "completion_note"}
    )
    if body.department_id and body.department_id != commitment.department_id:
        await service.active_department(ctx, body.department_id)
    for name, value in changes.items():
        setattr(commitment, name, value)
    action = "updated"
    if body.completed is True and commitment.completed_at is None:
        commitment.completed_at, commitment.completion_note = utcnow(), body.completion_note
        action = "completed"
    elif body.completed is False and commitment.completed_at is not None:
        commitment.completed_at = commitment.completion_note = None
        action = "reopened"
    return await _save_commitment(ctx, commitment, action)
