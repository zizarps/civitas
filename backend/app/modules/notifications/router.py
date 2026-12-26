import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select, update

from app.core.context import CurrentContext
from app.core.db import utcnow
from app.core.schemas import Input, Paging, Schema, paging
from app.modules.notifications.models import Notification, NotificationKind

router = APIRouter(prefix="/notifications", tags=["notifications"])


class NotificationOut(Schema):
    id: uuid.UUID
    kind: NotificationKind
    title: str
    body: str | None
    incident_id: uuid.UUID | None
    created_at: datetime
    read_at: datetime | None


class Inbox(Schema):
    items: list[NotificationOut]
    total: int
    unread: int


class Preferences(Input):
    muted: list[NotificationKind]


@router.get("")
async def list_notifications(
    ctx: CurrentContext,
    page: Annotated[Paging, Depends(paging)],
    unread_only: Annotated[bool, Query()] = False,
) -> Inbox:
    _ = ctx.org_id
    mine = Notification.user_id == ctx.user.id
    query = select(Notification).where(mine)
    if unread_only:
        query = query.where(Notification.read_at.is_(None))
    items = await ctx.db.scalars(
        query.order_by(Notification.created_at.desc()).limit(page.size).offset(page.offset)
    )
    total, unread = (
        await ctx.db.execute(
            select(
                func.count(),
                func.count().filter(Notification.read_at.is_(None)),
            ).where(mine)
        )
    ).one()
    return Inbox(
        items=[NotificationOut.model_validate(item) for item in items], total=total, unread=unread
    )


@router.post("/read", status_code=204)
async def mark_read(ctx: CurrentContext, notification_id: uuid.UUID | None = None) -> None:
    """Mark one notification as read, or all of them when no id is given."""
    query = update(Notification).where(
        Notification.user_id == ctx.user.id, Notification.read_at.is_(None)
    )
    if notification_id is not None:
        query = query.where(Notification.id == notification_id)
    await ctx.db.execute(query.values(read_at=utcnow()))
    await ctx.commit()


@router.get("/preferences")
async def get_preferences(ctx: CurrentContext) -> Preferences:
    return Preferences(muted=ctx.user.preferences.get("muted_notifications", []))


@router.put("/preferences")
async def set_preferences(ctx: CurrentContext, body: Preferences) -> Preferences:
    ctx.user.preferences = {
        **ctx.user.preferences,
        "muted_notifications": [kind.value for kind in body.muted],
    }
    await ctx.commit()
    return body
