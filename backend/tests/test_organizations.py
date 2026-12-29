import uuid
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.core.maintenance import owner_session
from app.core.permissions import SUPERADMIN
from app.modules.identity.models import Organization, Role, User, UserSession
from tests.conftest import INSIDE, PASSWORD, PASSWORD_HASH, Tenant, new_client, sign_in


@pytest.fixture
async def platform() -> AsyncClient:
    email = f"platform-{uuid.uuid4().hex[:8]}@test.example"
    async with owner_session() as db:
        role = (await db.scalars(select(Role).where(Role.key == SUPERADMIN))).one()
        db.add(User(role=role, email=email, full_name="Plataforma", password_hash=PASSWORD_HASH))
        await db.commit()
    return await sign_in(email)


def new_town(**values: Any) -> dict[str, Any]:
    tag = uuid.uuid4().hex[:8]
    return {
        "name": f"Municipalidad {tag}",
        "center": INSIDE,
        "zoom": 13.5,
        "administrator": {
            "email": f"admin-{tag}@test.example",
            "full_name": "Primera Administradora",
            "password": PASSWORD,
        },
        **values,
    }


async def test_a_new_municipality_is_ready_to_work(platform: AsyncClient):
    body = new_town(timezone="America/Punta_Arenas")
    response = await platform.post("/organizations", json=body)
    assert response.status_code == 201, response.text
    created = response.json()
    assert created["timezone"] == "America/Punta_Arenas"

    admin = await sign_in(body["administrator"]["email"])
    me = (await admin.get("/auth/me")).json()
    assert me["organization"] == created
    assert me["role"] == "Administrador municipal"
    categories = (await admin.get("/incident-categories")).json()
    main = [item for item in categories if item["parent_id"] is None]
    assert len(main) == 6
    incident = await admin.post(
        "/incidents",
        json={"category_id": main[0]["id"], "description": "Prueba", "location": INSIDE},
    )
    assert incident.status_code == 201, incident.text
    actions = [item["action"] for item in (await admin.get("/audit")).json()["items"]]
    assert {"organization.created", "user.created"} <= set(actions)

    listed = (await platform.get("/organizations")).json()
    row = next(item for item in listed if item["id"] == created["id"])
    assert row["active_accounts"] == 1
    assert row["last_login_at"] is not None


async def test_the_usual_categories_are_optional(platform: AsyncClient):
    body = new_town(standard_categories=False)
    assert (await platform.post("/organizations", json=body)).status_code == 201
    admin = await sign_in(body["administrator"]["email"])
    assert (await admin.get("/incident-categories")).json() == []


async def test_a_superadministrator_without_organization_can_start(platform: AsyncClient):
    """As on a new installation, where there is none to be in."""
    user_id = (await platform.get("/auth/me")).json()["id"]
    async with owner_session() as db:
        session = (
            await db.scalars(select(UserSession).where(UserSession.user_id == uuid.UUID(user_id)))
        ).one()
        session.organization_id = None
        await db.commit()
    assert (await platform.get("/auth/me")).json()["organization"] is None
    assert (await platform.get("/users")).json()["error"]["code"] == "organization_required"
    assert (await platform.get("/organizations")).status_code == 200
    created = (await platform.post("/organizations", json=new_town())).json()
    assert (await platform.get("/auth/me")).json()["organization"] == created

    # With one already chosen, creating another does not move them.
    await platform.post("/organizations", json=new_town())
    assert (await platform.get("/auth/me")).json()["organization"] == created


async def test_repeated_names_and_emails_leave_nothing_behind(platform: AsyncClient, town: Tenant):
    body = new_town(name=f"Ñuñoa {uuid.uuid4().hex[:8]}")
    assert (await platform.post("/organizations", json=body)).status_code == 201
    same = await platform.post("/organizations", json=new_town(name=body["name"].upper()))
    assert same.status_code == 409
    assert same.json()["error"]["details"] == {"field": "name"}

    taken = new_town()
    taken["administrator"]["email"] = town.emails["operator"].upper()
    response = await platform.post("/organizations", json=taken)
    assert response.status_code == 409
    assert response.json()["error"]["details"] == {"field": "administrator.email"}
    async with owner_session() as db:
        assert (
            await db.scalar(select(Organization).where(Organization.name == taken["name"])) is None
        )


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"timezone": "Europe/Madrid"}, "timezone"),
        ({"zoom": 3}, "zoom"),
        ({"center": {"lng": 0, "lat": 95}}, "center.lat"),
        ({"name": " "}, "name"),
    ],
)
async def test_invalid_settings_are_refused(platform: AsyncClient, change: Any, field: str):
    response = await platform.post("/organizations", json=new_town(**change))
    assert response.status_code == 422
    assert [item["field"] for item in response.json()["error"]["details"]] == [field]


async def test_a_name_needs_letters(platform: AsyncClient):
    response = await platform.post("/organizations", json=new_town(name="..."))
    assert response.status_code == 400
    assert response.json()["error"]["details"] == {"field": "name"}


async def test_a_municipality_configures_only_itself(town: Tenant, other_town: Tenant):
    admin = await town.as_("municipal_admin")
    path = f"/organizations/{town.id}"
    name = f"Renombrada {uuid.uuid4().hex[:8]}"
    changed = await admin.patch(
        path, json={"name": name, "center": {"lng": -70, "lat": -30}, "zoom": 12}
    )
    assert changed.status_code == 200, changed.text
    organization = (await admin.get("/auth/me")).json()["organization"]
    assert (organization["name"], organization["center_lng"], organization["zoom"]) == (
        name,
        -70,
        12,
    )
    audit = (await admin.get("/audit?action=organization.")).json()["items"]
    assert audit[0]["details"] == {"fields": ["center", "name", "zoom"]}

    assert (await admin.patch(path, json={"is_active": False})).status_code == 403
    outside = await admin.patch(f"/organizations/{other_town.id}", json={"name": "Ajena"})
    assert outside.status_code == 404
    assert (await admin.post("/organizations", json=new_town())).status_code == 403
    for role in ("security_director", "supervisor", "operator", "agent", "analyst", "auditor"):
        client = await town.as_(role)
        assert (await client.patch(path, json={"name": "No"})).status_code == 403, role


async def test_a_deactivated_municipality_cannot_sign_in(
    platform: AsyncClient, town: Tenant, other_town: Tenant
):
    operator = await town.as_("operator")
    neighbour = await other_town.as_("operator")
    path = f"/organizations/{town.id}"
    assert (await platform.patch(path, json={"is_active": False})).status_code == 200
    assert (await operator.get("/auth/me")).status_code == 401
    assert (await neighbour.get("/auth/me")).status_code == 200

    credentials = {"email": town.emails["operator"], "password": PASSWORD}
    refused = await new_client().post("/auth/login", json=credentials)
    assert refused.status_code == 403
    assert refused.json()["error"]["code"] == "organization_inactive"
    # A wrong password says nothing about the municipality.
    wrong = await new_client().post("/auth/login", json={**credentials, "password": "no"})
    assert wrong.status_code == 401
    # The platform can still look into it.
    assert (await platform.post(f"{path}/enter")).status_code == 200

    assert (await platform.patch(path, json={"is_active": True})).status_code == 200
    assert (await operator.get("/auth/me")).status_code == 401  # Closed sessions stay closed.
    assert (await sign_in(town.emails["operator"])) is not None


async def test_the_demo_does_not_change_its_settings(town: Tenant, monkeypatch: pytest.MonkeyPatch):
    from app.core.config import get_settings

    admin = await town.as_("municipal_admin")
    monkeypatch.setattr(get_settings(), "demo_mode", True)
    response = await admin.patch(f"/organizations/{town.id}", json={"name": "Otra"})
    assert response.json()["error"]["code"] == "demo_read_only"
