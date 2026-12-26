import uuid
from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.context import Context, require
from app.core.permissions import Permission as P
from app.core.schemas import Input, LongText, Schema
from app.modules.dispatch import service
from app.modules.dispatch.models import AssignmentStatus
from app.modules.incidents.router import incident_detail
from app.modules.incidents.schemas import IncidentDetail
from app.modules.resources.models import ResourceKind

router = APIRouter(tags=["dispatch"])

CanDispatch = Annotated[Context, Depends(require(P.DISPATCH_MANAGE))]
CanRespond = Annotated[Context, Depends(require(P.DISPATCH_MANAGE, P.DISPATCH_RESPOND))]


class Candidate(Schema):
    id: uuid.UUID
    code: str
    name: str
    kind: ResourceKind
    sector: str | None
    distance_m: int | None


class AssignmentCreate(Input):
    resource_id: uuid.UUID
    notes: LongText | None = None


class AssignmentProgress(Input):
    status: AssignmentStatus
    notes: LongText | None = None


class Reassignment(Input):
    resource_id: uuid.UUID
    reason: LongText


@router.get("/incidents/{incident_id}/candidates")
async def list_candidates(ctx: CanDispatch, incident_id: uuid.UUID) -> list[Candidate]:
    rows = await service.candidates(ctx, incident_id)
    return [Candidate(**service.candidate_out(resource, metres)) for resource, metres in rows]


@router.post("/incidents/{incident_id}/assignments", status_code=201)
async def assign(
    ctx: CanDispatch, incident_id: uuid.UUID, body: AssignmentCreate
) -> IncidentDetail:
    await service.assign(ctx, incident_id, body.resource_id, body.notes)
    return await incident_detail(ctx, incident_id)


@router.post("/assignments/{assignment_id}/progress")
async def report_progress(
    ctx: CanRespond, assignment_id: uuid.UUID, body: AssignmentProgress
) -> dict[str, uuid.UUID]:
    # The crew loses access to the incident once its assignment ends, so only the id returns.
    return {"incident_id": await service.advance(ctx, assignment_id, body.status, body.notes)}


@router.post("/assignments/{assignment_id}/reassign")
async def reassign(
    ctx: CanDispatch, assignment_id: uuid.UUID, body: Reassignment
) -> IncidentDetail:
    incident_id = await service.reassign(ctx, assignment_id, body.resource_id, body.reason)
    return await incident_detail(ctx, incident_id)
