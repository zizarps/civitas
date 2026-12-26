import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import AwareDatetime

from app.core.schemas import Input, LongText, Point, Schema, ShortText
from app.modules.dispatch.models import AssignmentStatus
from app.modules.incidents.models import IncidentSource, IncidentStatus, Priority
from app.modules.resources.models import ResourceKind


class Ref(Schema):
    id: uuid.UUID
    name: str


class UserRef(Schema):
    id: uuid.UUID
    full_name: str


class AssignedResource(Schema):
    id: uuid.UUID
    code: str
    name: str
    kind: ResourceKind


class AssignmentOut(Schema):
    id: uuid.UUID
    incident_id: uuid.UUID
    resource: AssignedResource
    status: AssignmentStatus
    assigned_by_name: str
    notes: str | None
    created_at: datetime
    acknowledged_at: datetime | None
    arrived_at: datetime | None
    ended_at: datetime | None


class IncidentOut(Schema):
    id: uuid.UUID
    code: str
    category: Ref
    subcategory: Ref | None
    priority: Priority
    status: IncidentStatus
    source: IncidentSource
    description: str
    address: str | None
    lng: float
    lat: float
    sector: Ref | None
    assignee: UserRef | None
    reported_at: datetime
    assigned_at: datetime | None
    attended_at: datetime | None
    closed_at: datetime | None
    closure_reason: str | None
    updated_at: datetime
    version: int


class IncidentListItem(IncidentOut):
    active_resources: list[str]


class TimelineEntry(Schema):
    id: uuid.UUID
    kind: str
    actor_name: str
    message: str | None
    details: dict[str, Any]
    created_at: datetime


class AttachmentOut(Schema):
    id: uuid.UUID
    filename: str
    content_type: str
    size: int
    created_at: datetime


class IncidentDetail(IncidentOut):
    allowed_statuses: list[IncidentStatus]
    assignments: list[AssignmentOut]
    timeline: list[TimelineEntry]
    attachments: list[AttachmentOut]


class IncidentCreate(Input):
    category_id: uuid.UUID
    subcategory_id: uuid.UUID | None = None
    priority: Priority | None = None
    source: IncidentSource = IncidentSource.PHONE
    description: LongText
    address: ShortText | None = None
    location: Point
    reported_at: AwareDatetime | None = None


class IncidentUpdate(Input):
    version: int
    category_id: uuid.UUID | None = None
    subcategory_id: uuid.UUID | None = None
    priority: Priority | None = None
    description: LongText | None = None
    address: ShortText | None = None
    location: Point | None = None
    assignee_id: uuid.UUID | None = None


class StatusChange(Input):
    status: IncidentStatus
    version: int
    reason: LongText | None = None


class NoteCreate(Input):
    message: LongText
    kind: Literal["note", "action"] = "note"


class CategoryOut(Schema):
    id: uuid.UUID
    parent_id: uuid.UUID | None
    name: str
    default_priority: Priority
    is_active: bool


class CategoryCreate(Input):
    name: ShortText
    parent_id: uuid.UUID | None = None
    default_priority: Priority = Priority.MEDIUM


class CategoryUpdate(Input):
    name: ShortText | None = None
    default_priority: Priority | None = None
    is_active: bool | None = None
