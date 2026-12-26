import uuid
from datetime import datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import AwareDatetime
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.core.context import Context, require
from app.core.errors import AppError, Conflict
from app.core.events import Event, emit
from app.core.permissions import Permission as P
from app.core.schemas import Input, LongText, Schema, ShortText
from app.modules.geo.models import Sector
from app.modules.incidents.schemas import Ref
from app.modules.resources.models import Resource
from app.modules.shifts.models import Shift, StaffMember

router = APIRouter(tags=["shifts"])

CanRead = Annotated[Context, Depends(require(P.SHIFTS_READ))]
CanManage = Annotated[Context, Depends(require(P.SHIFTS_MANAGE))]

MAX_SHIFT = timedelta(hours=16)
MAX_RANGE = timedelta(days=45)


class StaffOut(Schema):
    id: uuid.UUID
    badge: str
    full_name: str
    position: str
    is_available: bool


class StaffCreate(Input):
    badge: ShortText
    full_name: ShortText
    position: ShortText


class StaffUpdate(Input):
    full_name: ShortText | None = None
    position: ShortText | None = None
    is_available: bool | None = None


class ResourceRef(Schema):
    id: uuid.UUID
    code: str


class ShiftOut(Schema):
    id: uuid.UUID
    staff: StaffOut
    resource: ResourceRef | None
    sector: Ref | None
    starts_at: datetime
    ends_at: datetime
    notes: str | None


class ShiftInput(Input):
    staff_id: uuid.UUID
    resource_id: uuid.UUID | None = None
    sector_id: uuid.UUID | None = None
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    notes: LongText | None = None


@router.get("/staff")
async def list_staff(ctx: CanRead) -> list[StaffOut]:
    rows = await ctx.db.scalars(
        select(StaffMember)
        .where(StaffMember.organization_id == ctx.org_id)
        .order_by(StaffMember.full_name)
    )
    return [StaffOut.model_validate(row) for row in rows]


@router.post("/staff", status_code=201)
async def create_staff(ctx: CanManage, body: StaffCreate) -> StaffOut:
    duplicated = await ctx.db.scalar(
        select(StaffMember.id).where(
            StaffMember.organization_id == ctx.org_id, StaffMember.badge == body.badge
        )
    )
    if duplicated:
        raise Conflict("duplicate_badge", f"La credencial {body.badge} ya está registrada.")
    staff = StaffMember(organization_id=ctx.org_id, **body.model_dump())
    ctx.db.add(staff)
    await ctx.db.flush()
    ctx.audit("staff.created", "staff", staff.id)
    await ctx.commit()
    return StaffOut.model_validate(staff)


@router.patch("/staff/{staff_id}")
async def update_staff(ctx: CanManage, staff_id: uuid.UUID, body: StaffUpdate) -> StaffOut:
    staff = await ctx.load(StaffMember, staff_id)
    changes = body.model_dump(exclude_unset=True, exclude_none=True)
    for name, value in changes.items():
        setattr(staff, name, value)
    ctx.audit("staff.updated", "staff", staff.id, fields=sorted(changes))
    await ctx.commit()
    return StaffOut.model_validate(staff)


@router.get("/shifts")
async def list_shifts(
    ctx: CanRead, date_from: AwareDatetime, date_to: AwareDatetime
) -> list[ShiftOut]:
    if not timedelta() < date_to - date_from <= MAX_RANGE:
        raise AppError("invalid_range", "El periodo debe tener entre 1 y 45 días.")
    rows = await ctx.db.scalars(
        select(Shift)
        .where(
            Shift.organization_id == ctx.org_id,
            Shift.starts_at < date_to,
            Shift.ends_at > date_from,
        )
        .order_by(Shift.starts_at)
    )
    return [ShiftOut.model_validate(row) for row in rows]


async def _validate(ctx: Context, body: ShiftInput, shift_id: uuid.UUID | None) -> None:
    if not timedelta() < body.ends_at - body.starts_at <= MAX_SHIFT:
        raise AppError("invalid_duration", "Un turno debe durar entre 1 minuto y 16 horas.")
    staff = await ctx.load(StaffMember, body.staff_id)
    if not staff.is_available:
        raise Conflict("staff_unavailable", f"{staff.full_name} no está disponible.")
    if body.resource_id:
        await ctx.load(Resource, body.resource_id)
    if body.sector_id:
        await ctx.load(Sector, body.sector_id)
    overlap = await ctx.db.scalar(
        select(Shift)
        .where(
            Shift.staff_id == body.staff_id,
            func.tstzrange(Shift.starts_at, Shift.ends_at).op("&&")(
                func.tstzrange(body.starts_at, body.ends_at)
            ),
            Shift.id != shift_id if shift_id else Shift.id.is_not(None),
        )
        .limit(1)
    )
    if overlap:
        raise _conflict(overlap)


def _conflict(overlap: Shift | None = None) -> Conflict:
    details = {"starts_at": overlap.starts_at, "ends_at": overlap.ends_at} if overlap else None
    return Conflict(
        "shift_overlap", "La persona ya tiene un turno que se cruza con este horario.", details
    )


async def _save(ctx: Context, shift: Shift, action: str) -> ShiftOut:
    try:
        await ctx.db.flush()
    except IntegrityError as error:
        # Two supervisors saved at once: the exclusion constraint decides.
        if "ex_shifts_staff_overlap" in str(error.orig):
            raise _conflict() from error
        raise
    shift_id = shift.id
    ctx.audit(action, "shift", shift_id)
    emit(ctx.db, Event("shift.updated", {"id": shift_id}, (P.SHIFTS_READ,)))
    await ctx.commit()
    ctx.db.expire_all()
    return ShiftOut.model_validate(await ctx.load(Shift, shift_id))


@router.post("/shifts", status_code=201)
async def create_shift(ctx: CanManage, body: ShiftInput) -> ShiftOut:
    await _validate(ctx, body, None)
    shift = Shift(organization_id=ctx.org_id, **body.model_dump())
    ctx.db.add(shift)
    return await _save(ctx, shift, "shift.created")


@router.put("/shifts/{shift_id}")
async def update_shift(ctx: CanManage, shift_id: uuid.UUID, body: ShiftInput) -> ShiftOut:
    shift = await ctx.load(Shift, shift_id, lock=True)
    await _validate(ctx, body, shift_id)
    for name, value in body.model_dump().items():
        setattr(shift, name, value)
    return await _save(ctx, shift, "shift.updated")


@router.delete("/shifts/{shift_id}", status_code=204)
async def delete_shift(ctx: CanManage, shift_id: uuid.UUID) -> None:
    shift = await ctx.load(Shift, shift_id)
    ctx.audit("shift.deleted", "shift", shift.id, staff=shift.staff.full_name)
    await ctx.db.delete(shift)
    emit(ctx.db, Event("shift.updated", {"id": shift_id}, (P.SHIFTS_READ,)))
    await ctx.commit()
