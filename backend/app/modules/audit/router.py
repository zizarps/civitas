import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select

from app.core.context import Context, require
from app.core.permissions import Permission as P
from app.core.schemas import Page, Paging, Schema, paging
from app.modules.audit.models import AuditLog

router = APIRouter(prefix="/audit", tags=["audit"])


class AuditOut(Schema):
    id: uuid.UUID
    actor_name: str
    action: str
    entity: str
    entity_id: str | None
    ip: str | None
    details: dict[str, Any]
    created_at: datetime


@router.get("")
async def list_audit(
    ctx: Annotated[Context, Depends(require(P.AUDIT_READ))],
    page: Annotated[Paging, Depends(paging)],
    action: Annotated[str | None, Query(max_length=60)] = None,
    entity_id: Annotated[str | None, Query(max_length=60)] = None,
) -> Page[AuditOut]:
    conditions = [AuditLog.organization_id == ctx.org_id]
    if action:
        conditions.append(AuditLog.action.startswith(action, autoescape=True))
    if entity_id:
        conditions.append(AuditLog.entity_id == entity_id)
    total = await ctx.db.scalar(select(func.count()).select_from(AuditLog).where(*conditions))
    rows = await ctx.db.scalars(
        select(AuditLog)
        .where(*conditions)
        .order_by(AuditLog.created_at.desc())
        .limit(page.size)
        .offset(page.offset)
    )
    return Page(
        items=[AuditOut.model_validate(row) for row in rows],
        total=total or 0,
        page=page.page,
        size=page.size,
    )
