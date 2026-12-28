import os
import tempfile
import threading
import uuid
from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

HOST = os.environ.get("TEST_DB_HOST", "127.0.0.1:5432")
os.environ["DATABASE_URL"] = f"postgresql+asyncpg://civitas_app:civitas_app@{HOST}/civitas_test"
os.environ["OWNER_DATABASE_URL"] = (
    f"postgresql+asyncpg://civitas_owner:civitas_owner@{HOST}/civitas_test"
)
os.environ["ALLOWED_ORIGINS"] = "http://test"
os.environ["DEMO_MODE"] = "false"
os.environ["ATTACHMENTS_DIR"] = tempfile.mkdtemp(prefix="civitas-test-")
os.environ["REQUESTS_PER_MINUTE"] = "100000"
os.environ["LOGIN_ATTEMPTS_PER_IP_PER_MINUTE"] = "100000"

# CI provides a real Redis. Elsewhere a protocol-compatible in-memory server is enough.
if "TEST_REDIS_URL" in os.environ:
    os.environ["REDIS_URL"] = os.environ["TEST_REDIS_URL"]
else:
    from devtools.redis_server import create_server

    _redis = create_server(0)
    threading.Thread(target=_redis.serve_forever, daemon=True).start()
    os.environ["REDIS_URL"] = f"redis://127.0.0.1:{_redis.server_address[1]}/0"

import pytest
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, text

from alembic import command
from app.cli import sync_roles
from app.core.db import engine, utcnow
from app.core.maintenance import owner_session
from app.core.permissions import DEFAULT_ROLES, SUPERADMIN
from app.core.security import hash_password
from app.main import app
from app.modules.geo.models import Sector
from app.modules.identity.models import Organization, Role, User
from app.modules.incidents.models import IncidentCategory
from app.modules.resources.models import Resource, ResourceKind
from app.modules.shifts.models import Shift, StaffMember

PASSWORD = "correct-horse-battery"
PASSWORD_HASH = hash_password(PASSWORD)
SQUARE = "SRID=4326;MULTIPOLYGON(((-71.7 -35.5,-71.6 -35.5,-71.6 -35.4,-71.7 -35.4,-71.7 -35.5)))"
INSIDE = {"lng": -71.65, "lat": -35.45}


@dataclass
class Tenant:
    id: uuid.UUID
    category_id: uuid.UUID
    subcategory_id: uuid.UUID
    sector_id: uuid.UUID
    units: list[uuid.UUID]
    staff_id: uuid.UUID
    users: dict[str, uuid.UUID]
    emails: dict[str, str]
    clients: dict[str, AsyncClient] = field(default_factory=dict)

    async def as_(self, role: str) -> AsyncClient:
        if role not in self.clients:
            self.clients[role] = await sign_in(self.emails[role])
        return self.clients[role]

    async def incident(self, **values: Any) -> dict[str, Any]:
        client = await self.as_("operator")
        body = {
            "category_id": str(self.category_id),
            "description": "Luminaria apagada",
            "location": INSIDE,
            **values,
        }
        response = await client.post("/incidents", json=body)
        assert response.status_code == 201, response.text
        return response.json()


def new_client(**kwargs: Any) -> AsyncClient:
    return AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test/api/v1",
        headers={"Origin": "http://test"},
        **kwargs,
    )


async def sign_in(email: str) -> AsyncClient:
    client = new_client()
    response = await client.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return client


def alembic_config() -> Config:
    return Config("alembic.ini")


@pytest.fixture(scope="session", autouse=True)
def database() -> Iterator[None]:
    import asyncio

    async def reset() -> None:
        async with owner_session() as db:
            # Where one role owns everything, PostGIS's own tables must survive the reset.
            tables = await db.scalars(
                text(
                    "SELECT c.relname FROM pg_class c "
                    "WHERE c.relkind IN ('r', 'p') "
                    "AND c.relnamespace = 'public'::regnamespace "
                    "AND NOT EXISTS (SELECT 1 FROM pg_depend d "
                    "WHERE d.classid = 'pg_class'::regclass AND d.objid = c.oid "
                    "AND d.deptype = 'e')"
                )
            )
            for table in tables.all():
                await db.execute(text(f'DROP TABLE "{table}" CASCADE'))
            await db.commit()

    asyncio.run(reset())
    command.upgrade(alembic_config(), "head")
    asyncio.run(sync_roles())
    yield


async def build_tenant(name: str) -> Tenant:
    tag = uuid.uuid4().hex[:8]
    async with owner_session() as db:
        roles = {role.key: role for role in await db.scalars(select(Role))}
        org = Organization(name=name, slug=f"{name}-{tag}", center_lng=-71.65, center_lat=-35.45)
        db.add(org)
        await db.flush()
        users = {
            key: User(
                organization_id=org.id,
                role=roles[key],
                email=f"{key}-{tag}@test.example",
                full_name=f"{key} {name}",
                password_hash=PASSWORD_HASH,
            )
            for key in DEFAULT_ROLES
            if key != SUPERADMIN
        }
        db.add_all(users.values())
        category = IncidentCategory(organization_id=org.id, name="Infraestructura")
        sector = Sector(organization_id=org.id, name="Centro", code="S1", geom=SQUARE)
        units = [
            Resource(
                organization_id=org.id,
                code=f"M-{number}",
                name=f"Móvil {number}",
                kind=ResourceKind.VEHICLE,
                odometer_km=1000,
                location=func.ST_SetSRID(func.ST_MakePoint(-71.65 + number * 0.01, -35.45), 4326),
            )
            for number in (1, 2, 3)
        ]
        db.add_all([category, sector, *units])
        await db.flush()
        subcategory = IncidentCategory(
            organization_id=org.id, parent_id=category.id, name="Luminaria"
        )
        staff = StaffMember(
            organization_id=org.id,
            user_id=users["agent"].id,
            badge="F-1",
            full_name="Agente",
            position="Patrullero",
        )
        db.add_all([subcategory, staff])
        await db.flush()
        # The agent is on duty in the first unit.
        db.add(
            Shift(
                organization_id=org.id,
                staff_id=staff.id,
                resource_id=units[0].id,
                starts_at=utcnow() - timedelta(hours=1),
                ends_at=utcnow() + timedelta(hours=1),
            )
        )
        await db.commit()
        return Tenant(
            id=org.id,
            category_id=category.id,
            subcategory_id=subcategory.id,
            sector_id=sector.id,
            units=[unit.id for unit in units],
            staff_id=staff.id,
            users={key: user.id for key, user in users.items()},
            emails={key: user.email for key, user in users.items()},
        )


@pytest.fixture
async def town() -> AsyncIterator[Tenant]:
    tenant = await build_tenant("a")
    yield tenant
    for client in tenant.clients.values():
        await client.aclose()


@pytest.fixture
async def other_town() -> AsyncIterator[Tenant]:
    tenant = await build_tenant("b")
    yield tenant
    for client in tenant.clients.values():
        await client.aclose()


@pytest.fixture(scope="session", autouse=True)
async def close_pool() -> AsyncIterator[None]:
    yield
    await engine.dispose()
