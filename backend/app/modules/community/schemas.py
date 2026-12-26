import uuid
from datetime import date, datetime
from typing import Annotated, Any, Self

from pydantic import AwareDatetime, Field, model_validator

from app.core.schemas import Input, LongText, Schema, ShortText
from app.modules.community.models import (
    InfrastructureTopic,
    MeetingKind,
    OrganizationKind,
    RequestKind,
    RequestStatus,
)
from app.modules.incidents.schemas import Ref


class DepartmentOut(Schema):
    id: uuid.UUID
    name: str
    is_active: bool


class DepartmentCreate(Input):
    name: ShortText


class DepartmentUpdate(Input):
    name: ShortText | None = None
    is_active: bool | None = None


class CommunityOrganizationOut(Schema):
    id: uuid.UUID
    name: str
    kind: OrganizationKind
    sector: Ref | None
    contact: str | None
    is_active: bool


class CommunityOrganizationInput(Input):
    name: ShortText
    kind: OrganizationKind
    sector_id: uuid.UUID | None = None
    contact: ShortText | None = None
    is_active: bool = True


class RequestOut(Schema):
    id: uuid.UUID
    code: str
    kind: RequestKind
    topic: InfrastructureTopic | None
    subject: str
    address: str | None
    sector: Ref | None
    community_organization: Ref | None
    department: Ref | None
    status: RequestStatus
    satisfaction: int | None
    created_at: datetime
    updated_at: datetime
    closed_at: datetime | None
    version: int


class RequestEventOut(Schema):
    id: uuid.UUID
    actor_name: str
    kind: str
    message: str | None
    details: dict[str, Any]
    created_at: datetime


class RequestRef(Schema):
    id: uuid.UUID
    code: str


class MeetingRef(Schema):
    id: uuid.UUID
    title: str


class CommitmentOut(Schema):
    id: uuid.UUID
    description: str
    due_on: date
    department: Ref
    meeting: MeetingRef | None
    request: RequestRef | None
    completed_at: datetime | None
    completion_note: str | None


class RequestDetail(RequestOut):
    description: str
    contact: str | None
    resolution: str | None
    allowed_statuses: list[RequestStatus]
    timeline: list[RequestEventOut]
    commitments: list[CommitmentOut]


class RequestInput(Input):
    kind: RequestKind
    topic: InfrastructureTopic | None = None
    subject: ShortText
    description: LongText
    address: ShortText | None = None
    contact: ShortText | None = None
    sector_id: uuid.UUID | None = None
    community_organization_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def topic_matches_kind(self) -> Self:
        if (self.kind == RequestKind.INFRASTRUCTURE) != (self.topic is not None):
            raise ValueError("Infrastructure requests, and only those, have a topic")
        return self


class RequestUpdate(RequestInput):
    version: int


class RequestStatusChange(Input):
    status: RequestStatus
    version: int
    department_id: uuid.UUID | None = None
    message: LongText | None = None


class RequestNote(Input):
    message: LongText


class SatisfactionInput(Input):
    version: int
    score: Annotated[int, Field(ge=1, le=5)]


class RecurringProblem(Schema):
    topic: InfrastructureTopic
    sector: Ref | None
    total: int
    open: int
    last_reported_at: datetime


class MeetingOut(Schema):
    id: uuid.UUID
    kind: MeetingKind
    title: str
    starts_at: datetime
    place: str
    sector: Ref | None
    community_organization: Ref | None
    attendance: int | None
    minutes: str | None
    is_cancelled: bool


class MeetingInput(Input):
    kind: MeetingKind
    title: ShortText
    starts_at: AwareDatetime
    place: ShortText
    sector_id: uuid.UUID | None = None
    community_organization_id: uuid.UUID | None = None
    attendance: Annotated[int, Field(ge=0, le=100_000)] | None = None
    minutes: LongText | None = None
    is_cancelled: bool = False


class CommitmentCreate(Input):
    description: LongText
    due_on: date
    department_id: uuid.UUID
    meeting_id: uuid.UUID | None = None
    request_id: uuid.UUID | None = None


class CommitmentUpdate(Input):
    description: LongText | None = None
    due_on: date | None = None
    department_id: uuid.UUID | None = None
    completed: bool | None = None
    completion_note: LongText | None = None


class CommunitySummary(Schema):
    open_requests: int
    unreferred_requests: int
    pending_commitments: int
    overdue_commitments: int
    upcoming_meetings: int
    # Average of the last 90 days, null without answers.
    satisfaction: float | None
    satisfaction_answers: int
