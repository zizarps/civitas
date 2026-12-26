import uuid
from datetime import datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from pydantic import EmailStr, Field, SecretStr
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import ratelimit
from app.core.config import get_settings
from app.core.context import SESSION_COOKIE, Context, CurrentContext, require
from app.core.db import bind_organization, get_db, utcnow
from app.core.errors import AppError, Conflict, Forbidden, NotFound, Unauthorized
from app.core.permissions import Permission as P
from app.core.schemas import Input, Schema, ShortText
from app.core.security import hash_password, hash_token, new_token, verify_password
from app.modules.identity.models import Organization, Role, User, UserSession

router = APIRouter(tags=["identity"])

Password = Annotated[SecretStr, Field(min_length=12, max_length=128)]
CanReadUsers = Annotated[Context, Depends(require(P.USERS_READ))]
CanManageUsers = Annotated[Context, Depends(require(P.USERS_MANAGE))]
IsPlatform = Annotated[Context, Depends(require(P.PLATFORM_MANAGE))]


class LoginInput(Input):
    email: Annotated[str, Field(max_length=254)]
    password: Annotated[SecretStr, Field(max_length=128)]


class OrganizationOut(Schema):
    id: uuid.UUID
    name: str
    timezone: str
    center_lng: float
    center_lat: float
    zoom: float


class Me(Schema):
    id: uuid.UUID
    email: str
    full_name: str
    role: str
    permissions: list[str]
    organization: OrganizationOut | None


class RoleOut(Schema):
    id: uuid.UUID
    key: str
    name: str
    permissions: list[str]


class UserOut(Schema):
    id: uuid.UUID
    email: str
    full_name: str
    role: RoleOut
    is_active: bool
    last_login_at: datetime | None


class AssigneeOut(Schema):
    id: uuid.UUID
    full_name: str


class UserCreate(Input):
    email: EmailStr
    full_name: ShortText
    role_id: uuid.UUID
    password: Password


class UserUpdate(Input):
    full_name: ShortText | None = None
    role_id: uuid.UUID | None = None
    is_active: bool | None = None
    password: Password | None = None


class PasswordChange(Input):
    current: SecretStr
    new: Password


class SessionOut(Schema):
    id: uuid.UUID
    user_name: str
    ip: str | None
    user_agent: str | None
    created_at: datetime
    last_seen_at: datetime
    is_current: bool


async def _me(ctx: Context) -> Me:
    organization = (
        await ctx.db.get(Organization, ctx.organization_id) if ctx.organization_id else None
    )
    return Me(
        id=ctx.user.id,
        email=ctx.user.email,
        full_name=ctx.user.full_name,
        role=ctx.user.role.name,
        permissions=sorted(ctx.permissions),
        organization=OrganizationOut.model_validate(organization) if organization else None,
    )


@router.post("/auth/login")
async def login(
    request: Request,
    response: Response,
    body: LoginInput,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Me:
    settings = get_settings()
    ip = request.client.host if request.client else "unknown"
    email = body.email.strip().lower()
    await ratelimit.hit(f"login:ip:{ip}", settings.login_attempts_per_ip_per_minute)
    await ratelimit.hit(f"login:email:{hash_token(email)}", settings.login_attempts_per_minute)

    user = await db.scalar(select(User).where(User.email == email))
    valid = verify_password(body.password.get_secret_value(), user.password_hash if user else None)
    if user is None or not valid or not user.is_active:
        if user is not None and user.organization_id is not None:
            await bind_organization(db, user.organization_id)
            failed = Context(db, user, frozenset(), user.organization_id, ip=ip)
            failed.audit("auth.login_failed", "user", user.id)
            await failed.commit()
        raise Unauthorized("invalid_credentials", "El correo o la contraseña no son correctos.")

    organization_id = user.organization_id
    if organization_id is None:
        organization_id = await db.scalar(
            select(Organization.id).order_by(Organization.name).limit(1)
        )
    token, now = new_token(), utcnow()
    session = UserSession(
        user_id=user.id,
        organization_id=organization_id,
        token_hash=hash_token(token),
        ip=ip,
        user_agent=(request.headers.get("user-agent") or "")[:300],
        expires_at=now + timedelta(hours=settings.session_ttl_hours),
    )
    db.add(session)
    user.last_login_at = now
    await bind_organization(db, organization_id)
    ctx = Context(db, user, frozenset(user.role.permissions), organization_id, ip=ip)
    if organization_id is not None:
        ctx.audit("auth.login", "user", user.id)
    await ctx.commit()
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=settings.session_ttl_hours * 3600,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        path="/api",
    )
    return await _me(ctx)


@router.post("/auth/logout", status_code=204)
async def logout(ctx: CurrentContext, response: Response) -> None:
    await ctx.db.execute(
        update(UserSession).where(UserSession.id == ctx.session_id).values(revoked_at=utcnow())
    )
    if ctx.organization_id:
        ctx.audit("auth.logout", "user", ctx.user.id)
    await ctx.commit()
    response.delete_cookie(SESSION_COOKIE, path="/api")


@router.get("/auth/me")
async def me(ctx: CurrentContext) -> Me:
    return await _me(ctx)


@router.post("/auth/password", status_code=204)
async def change_password(ctx: CurrentContext, body: PasswordChange) -> None:
    if get_settings().demo_mode:
        raise Forbidden("demo_read_only", "Las cuentas de demostración no cambian de contraseña.")
    await ratelimit.hit(f"password:{ctx.user.id}", get_settings().login_attempts_per_minute)
    if not verify_password(body.current.get_secret_value(), ctx.user.password_hash):
        raise AppError("invalid_credentials", "La contraseña actual no es correcta.")
    ctx.user.password_hash = hash_password(body.new.get_secret_value())
    await _revoke_sessions(ctx, ctx.user.id, keep=ctx.session_id)
    if ctx.organization_id:
        ctx.audit("auth.password_changed", "user", ctx.user.id)
    await ctx.commit()


@router.get("/organizations")
async def list_organizations(ctx: IsPlatform) -> list[OrganizationOut]:
    rows = await ctx.db.scalars(select(Organization).order_by(Organization.name))
    return [OrganizationOut.model_validate(row) for row in rows]


@router.post("/organizations/{organization_id}/enter")
async def enter_organization(ctx: IsPlatform, organization_id: uuid.UUID) -> Me:
    if await ctx.db.get(Organization, organization_id) is None:
        raise NotFound
    await ctx.db.execute(
        update(UserSession)
        .where(UserSession.id == ctx.session_id)
        .values(organization_id=organization_id)
    )
    await bind_organization(ctx.db, organization_id)
    ctx.organization_id = organization_id
    ctx.audit("platform.organization_entered", "organization", organization_id)
    await ctx.commit()
    return await _me(ctx)


@router.get("/roles")
async def list_roles(ctx: CanReadUsers) -> list[RoleOut]:
    rows = await ctx.db.scalars(select(Role).order_by(func.cardinality(Role.permissions).desc()))
    return [RoleOut.model_validate(row) for row in rows if _can_grant(ctx, row)]


@router.get("/assignees")
async def list_assignees(
    ctx: Annotated[Context, Depends(require(P.INCIDENTS_UPDATE))],
) -> list[AssigneeOut]:
    """People who can be responsible for an incident: names only, no account data."""
    rows = await ctx.db.scalars(
        select(User)
        .where(User.organization_id == ctx.org_id, User.is_active)
        .order_by(User.full_name)
    )
    return [AssigneeOut.model_validate(row) for row in rows]


@router.get("/users")
async def list_users(ctx: CanReadUsers) -> list[UserOut]:
    rows = await ctx.db.scalars(
        select(User).where(User.organization_id == ctx.org_id).order_by(User.full_name)
    )
    return [UserOut.model_validate(row) for row in rows]


def _can_grant(ctx: Context, role: Role) -> bool:
    """Nobody hands out a permission they do not hold. Agents' reduced scope is always safe."""
    held = ctx.permissions | {P.INCIDENTS_READ_ASSIGNED, P.DISPATCH_RESPOND}
    return held.issuperset(role.permissions)


async def _role(ctx: Context, role_id: uuid.UUID) -> Role:
    role = await ctx.db.get(Role, role_id)
    if role is None:
        raise NotFound("El rol no existe.")
    if not _can_grant(ctx, role):
        raise Forbidden("role_too_high", "No puedes otorgar un rol con más permisos que el tuyo.")
    return role


async def _revoke_sessions(ctx: Context, user_id: uuid.UUID, keep: uuid.UUID | None = None) -> None:
    query = update(UserSession).where(
        UserSession.user_id == user_id, UserSession.revoked_at.is_(None)
    )
    if keep is not None:
        query = query.where(UserSession.id != keep)
    await ctx.db.execute(query.values(revoked_at=utcnow()))


async def _user(ctx: Context, user_id: uuid.UUID) -> User:
    user = await ctx.db.scalar(
        select(User).where(User.id == user_id, User.organization_id == ctx.org_id)
    )
    if user is None:
        raise NotFound("La cuenta no existe.")
    return user


@router.post("/users", status_code=201)
async def create_user(ctx: CanManageUsers, body: UserCreate) -> UserOut:
    role = await _role(ctx, body.role_id)
    email = body.email.lower()
    if await ctx.db.scalar(select(User.id).where(User.email == email)):
        raise Conflict("duplicate_email", "Ese correo ya tiene una cuenta.")
    user = User(
        organization_id=ctx.org_id,
        role_id=role.id,
        role=role,
        email=email,
        full_name=body.full_name,
        password_hash=hash_password(body.password.get_secret_value()),
    )
    ctx.db.add(user)
    await ctx.db.flush()
    ctx.audit("user.created", "user", user.id, role=role.key)
    await ctx.commit()
    return UserOut.model_validate(user)


@router.patch("/users/{user_id}")
async def update_user(ctx: CanManageUsers, user_id: uuid.UUID, body: UserUpdate) -> UserOut:
    user = await _user(ctx, user_id)
    given = body.model_fields_set
    if user.id == ctx.user.id and given & {"role_id", "is_active"}:
        raise AppError("own_account", "No puedes cambiar tu propio rol ni desactivar tu cuenta.")
    if not _can_grant(ctx, user.role):
        raise Forbidden("role_too_high", "Esa cuenta tiene más permisos que la tuya.")
    if body.full_name:
        user.full_name = body.full_name
    if body.role_id:
        user.role = await _role(ctx, body.role_id)
    if body.is_active is not None:
        user.is_active = body.is_active
    if body.password:
        user.password_hash = hash_password(body.password.get_secret_value())
    if body.password or body.is_active is False:
        await _revoke_sessions(ctx, user.id)
    ctx.audit("user.updated", "user", user.id, fields=sorted(given))
    await ctx.commit()
    return UserOut.model_validate(user)


@router.get("/sessions")
async def list_sessions(ctx: CanReadUsers) -> list[SessionOut]:
    rows = await ctx.db.scalars(
        select(UserSession)
        .join(User, User.id == UserSession.user_id)
        .where(
            User.organization_id == ctx.org_id,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > utcnow(),
        )
        .order_by(UserSession.last_seen_at.desc())
        .limit(200)
    )
    return [
        SessionOut(
            id=row.id,
            user_name=row.user.full_name,
            ip=row.ip,
            user_agent=row.user_agent,
            created_at=row.created_at,
            last_seen_at=row.last_seen_at,
            is_current=row.id == ctx.session_id,
        )
        for row in rows
    ]


@router.delete("/sessions/{session_id}", status_code=204)
async def revoke_session(ctx: CanManageUsers, session_id: uuid.UUID) -> None:
    session = await ctx.db.scalar(
        select(UserSession)
        .join(User, User.id == UserSession.user_id)
        .where(UserSession.id == session_id, User.organization_id == ctx.org_id)
    )
    if session is None:
        raise NotFound("La sesión no existe.")
    session.revoked_at = utcnow()
    ctx.audit("session.revoked", "user", session.user_id)
    await ctx.commit()
