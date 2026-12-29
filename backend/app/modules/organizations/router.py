"""Municipalities: creating them, entering them and their settings."""

import re
import unicodedata
import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import EmailStr, Field
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from app.core.context import Context, require
from app.core.db import bind_organization, utcnow
from app.core.errors import AppError, Conflict, NotFound
from app.core.permissions import MUNICIPAL_ADMIN
from app.core.permissions import Permission as P
from app.core.schemas import Input, Point, ShortText
from app.modules.identity.models import Organization, Role, User, UserSession
from app.modules.identity.router import Me, OrganizationOut, Password, new_account, profile
from app.modules.incidents.defaults import add_standard_categories

router = APIRouter(prefix="/organizations", tags=["organizations"])

# A superadministrator may have no organization yet, so these routes do not ask for one.
IsPlatform = Annotated[Context, Depends(require(P.PLATFORM_MANAGE, tenant=False))]
CanConfigure = Annotated[
    Context, Depends(require(P.SETTINGS_MANAGE, P.PLATFORM_MANAGE, tenant=False))
]

Timezone = Literal["America/Santiago", "America/Punta_Arenas", "Pacific/Easter"]
Zoom = Annotated[float, Field(ge=8, le=18)]


class OrganizationSummary(OrganizationOut):
    is_active: bool
    created_at: datetime
    active_accounts: int
    last_login_at: datetime | None


class FirstAdministrator(Input):
    email: EmailStr
    full_name: ShortText
    password: Password


class OrganizationCreate(Input):
    name: ShortText
    timezone: Timezone = "America/Santiago"
    center: Point
    zoom: Zoom
    standard_categories: bool = True
    administrator: FirstAdministrator


class OrganizationUpdate(Input):
    name: ShortText | None = None
    timezone: Timezone | None = None
    center: Point | None = None
    zoom: Zoom | None = None
    is_active: bool | None = None


def slugify(name: str) -> str:
    """Names that differ only in case, accents or punctuation are the same municipality."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    slug = re.sub(r"[^a-z0-9]+", "-", plain).strip("-")
    if not slug:
        raise AppError("invalid_name", "El nombre necesita letras o números.", {"field": "name"})
    return slug


async def _flush_unique(ctx: Context) -> None:
    try:
        await ctx.db.flush()
    except IntegrityError as error:
        if "uq_organizations_slug" in str(error.orig):
            raise Conflict(
                "duplicate_name", "Ya existe un municipio con ese nombre.", {"field": "name"}
            ) from error
        raise


async def _work_in(ctx: Context, organization_id: uuid.UUID) -> None:
    """Scope the rest of the request, its audit record included, to that organization."""
    await bind_organization(ctx.db, organization_id)
    ctx.organization_id = organization_id


async def _move_session(ctx: Context, organization_id: uuid.UUID) -> None:
    await ctx.db.execute(
        update(UserSession)
        .where(UserSession.id == ctx.session_id)
        .values(organization_id=organization_id)
    )


@router.get("")
async def list_organizations(ctx: IsPlatform) -> list[OrganizationSummary]:
    rows = await ctx.db.execute(
        select(
            Organization,
            func.count(User.id).filter(User.is_active),
            func.max(User.last_login_at),
        )
        .outerjoin(User, User.organization_id == Organization.id)
        .group_by(Organization.id)
        .order_by(Organization.name)
    )
    return [
        OrganizationSummary(
            **OrganizationOut.model_validate(organization).model_dump(),
            is_active=organization.is_active,
            created_at=organization.created_at,
            active_accounts=accounts,
            last_login_at=last_login_at,
        )
        for organization, accounts, last_login_at in rows
    ]


@router.post("", status_code=201)
async def create_organization(ctx: IsPlatform, body: OrganizationCreate) -> OrganizationOut:
    """Ready to work: with someone who can sign in and, if wanted, the usual categories."""
    organization = Organization(
        name=body.name,
        slug=slugify(body.name),
        timezone=body.timezone,
        center_lng=body.center.lng,
        center_lat=body.center.lat,
        zoom=body.zoom,
    )
    ctx.db.add(organization)
    await _flush_unique(ctx)
    if ctx.organization_id is None:
        await _move_session(ctx, organization.id)
    await _work_in(ctx, organization.id)
    role = (await ctx.db.scalars(select(Role).where(Role.key == MUNICIPAL_ADMIN))).one()
    administrator = await new_account(
        ctx,
        role,
        email=body.administrator.email,
        full_name=body.administrator.full_name,
        password=body.administrator.password,
        field="administrator.email",
    )
    if body.standard_categories:
        await add_standard_categories(ctx.db, organization.id)
    ctx.audit("organization.created", "organization", organization.id, name=organization.name)
    ctx.audit("user.created", "user", administrator.id, role=role.key)
    await ctx.commit()
    return OrganizationOut.model_validate(organization)


@router.patch("/{organization_id}")
async def update_organization(
    ctx: CanConfigure, organization_id: uuid.UUID, body: OrganizationUpdate
) -> OrganizationOut:
    """A municipality changes its own settings. Only the platform touches others."""
    if organization_id != ctx.organization_id and not ctx.can(P.PLATFORM_MANAGE):
        raise NotFound
    if body.is_active is not None:
        ctx.ensure(P.PLATFORM_MANAGE)
    organization = await ctx.db.get(Organization, organization_id, with_for_update=True)
    if organization is None:
        raise NotFound
    if body.name and body.name != organization.name:
        organization.name, organization.slug = body.name, slugify(body.name)
    if body.timezone:
        organization.timezone = body.timezone
    if body.center:
        organization.center_lng, organization.center_lat = body.center.lng, body.center.lat
    if body.zoom:
        organization.zoom = body.zoom
    if body.is_active is not None:
        organization.is_active = body.is_active
    await _flush_unique(ctx)
    if body.is_active is False:
        await ctx.db.execute(
            update(UserSession)
            .where(
                UserSession.user_id.in_(
                    select(User.id).where(User.organization_id == organization.id)
                ),
                UserSession.revoked_at.is_(None),
            )
            .values(revoked_at=utcnow())
        )
    await _work_in(ctx, organization.id)
    ctx.audit(
        "organization.updated",
        "organization",
        organization.id,
        fields=sorted(body.model_fields_set),
    )
    await ctx.commit()
    return OrganizationOut.model_validate(organization)


@router.post("/{organization_id}/enter")
async def enter_organization(ctx: IsPlatform, organization_id: uuid.UUID) -> Me:
    if await ctx.db.get(Organization, organization_id) is None:
        raise NotFound
    await _move_session(ctx, organization_id)
    await _work_in(ctx, organization_id)
    ctx.audit("platform.organization_entered", "organization", organization_id)
    await ctx.commit()
    return await profile(ctx)
