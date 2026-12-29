"""Request context: who is calling, for which organization, with what permissions."""

import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import timedelta
from typing import Annotated, Any

from fastapi import Depends, Request
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import events
from app.core.config import get_settings
from app.core.db import bind_organization, get_db, utcnow
from app.core.errors import AppError, Forbidden, NotFound, Unauthorized
from app.core.permissions import Permission
from app.core.security import hash_token
from app.core.tenancy import TenantMixin
from app.modules.audit.models import AuditLog
from app.modules.identity.models import Organization, User, UserSession

SESSION_COOKIE = "civitas_session"

# Published demo accounts can explore administration but not change it.
_LOCKED_IN_DEMO = frozenset(
    {Permission.USERS_MANAGE, Permission.SETTINGS_MANAGE, Permission.PLATFORM_MANAGE}
)


@dataclass
class Context:
    db: AsyncSession
    user: User
    permissions: frozenset[str]
    organization_id: uuid.UUID | None
    session_id: uuid.UUID | None = None
    ip: str | None = None

    @property
    def org_id(self) -> uuid.UUID:
        if self.organization_id is None:
            raise AppError("organization_required", "Selecciona una organización para continuar.")
        return self.organization_id

    def can(self, permission: Permission) -> bool:
        return permission in self.permissions

    def ensure(self, *permissions: Permission) -> None:
        """Require at least one of the given permissions."""
        if not any(self.can(permission) for permission in permissions):
            raise Forbidden("forbidden", "Tu rol no permite realizar esta acción.")

    async def load[T: TenantMixin](
        self, model: type[T], entity_id: uuid.UUID, *, lock: bool = False
    ) -> T:
        """Fetch a record of the current tenant, or fail as if it did not exist."""
        query = select(model).where(model.id == entity_id, model.organization_id == self.org_id)
        if lock:
            query = query.with_for_update(of=model).execution_options(populate_existing=True)
        record = (await self.db.execute(query)).unique().scalar_one_or_none()
        if record is None:
            raise NotFound
        return record

    def audit(self, action: str, entity: str, entity_id: object = None, **details: Any) -> None:
        self.db.add(
            AuditLog(
                organization_id=self.org_id,
                actor_id=self.user.id,
                actor_name=self.user.full_name,
                action=action,
                entity=entity,
                entity_id=str(entity_id) if entity_id is not None else None,
                ip=self.ip,
                details=details,
            )
        )

    async def commit(self) -> None:
        await events.commit(self.db)


async def resolve_session(db: AsyncSession, token: str | None) -> UserSession | None:
    if not token:
        return None
    now = utcnow()
    return (
        await db.execute(
            select(UserSession)
            .join(User, User.id == UserSession.user_id)
            .outerjoin(Organization, Organization.id == User.organization_id)
            .where(
                UserSession.token_hash == hash_token(token),
                UserSession.revoked_at.is_(None),
                UserSession.expires_at > now,
                User.is_active,
                or_(User.organization_id.is_(None), Organization.is_active),
            )
        )
    ).scalar_one_or_none()


def origin_allowed(origin: str | None) -> bool:
    return origin is not None and origin.rstrip("/") in get_settings().allowed_origins


async def get_context(request: Request, db: Annotated[AsyncSession, Depends(get_db)]) -> Context:
    session = await resolve_session(db, request.cookies.get(SESSION_COOKIE))
    if session is None:
        raise Unauthorized("unauthenticated", "Tu sesión expiró o no es válida.")
    if utcnow() - session.last_seen_at > timedelta(minutes=1):
        session.last_seen_at = utcnow()
        await db.commit()
    await bind_organization(db, session.organization_id)
    return Context(
        db=db,
        user=session.user,
        permissions=frozenset(session.user.role.permissions),
        organization_id=session.organization_id,
        session_id=session.id,
        ip=request.client.host if request.client else None,
    )


CurrentContext = Annotated[Context, Depends(get_context)]


def require(*permissions: Permission, tenant: bool = True) -> Callable[..., Awaitable[Context]]:
    """Route dependency: the caller holds at least one permission, by default within a tenant."""

    async def dependency(request: Request, ctx: CurrentContext) -> Context:
        ctx.ensure(*permissions)
        if tenant:
            _ = ctx.org_id
        if (
            get_settings().demo_mode
            and request.method not in ("GET", "HEAD")
            and _LOCKED_IN_DEMO.intersection(permissions)
        ):
            raise Forbidden(
                "demo_read_only",
                "Las cuentas y la configuración son de solo lectura en la demostración.",
            )
        return ctx

    return dependency
