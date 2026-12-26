import uuid
from collections.abc import Iterable

from sqlalchemy import any_, literal, select

from app.core.context import Context
from app.core.events import Event, emit
from app.core.permissions import Permission
from app.modules.identity.models import Role, User
from app.modules.incidents.models import Incident
from app.modules.notifications.models import Notification, NotificationKind


async def users_with(ctx: Context, permission: Permission) -> list[uuid.UUID]:
    query = (
        select(User.id)
        .join(Role, Role.id == User.role_id)
        .where(
            User.organization_id == ctx.org_id,
            User.is_active,
            literal(permission.value) == any_(Role.permissions),
        )
    )
    return list((await ctx.db.scalars(query)).all())


async def notify(
    ctx: Context,
    user_ids: Iterable[uuid.UUID],
    kind: NotificationKind,
    title: str,
    *,
    body: str | None = None,
    incident: Incident | None = None,
) -> None:
    """Notify users of the current tenant, except the actor and those who muted this kind."""
    targets = set(user_ids) - {ctx.user.id}
    if not targets:
        return
    preferences = await ctx.db.execute(
        select(User.id, User.preferences).where(
            User.id.in_(targets), User.organization_id == ctx.org_id, User.is_active
        )
    )
    recipients = [
        user_id
        for user_id, values in preferences.all()
        if kind.value not in values.get("muted_notifications", [])
    ]
    for user_id in recipients:
        ctx.db.add(
            Notification(
                organization_id=ctx.org_id,
                user_id=user_id,
                kind=kind,
                title=title,
                body=body,
                incident_id=incident.id if incident else None,
            )
        )
    if recipients:
        emit(
            ctx.db,
            Event(
                "notification.created",
                {"title": title, "kind": kind.value},
                user_ids=tuple(recipients),
            ),
        )
