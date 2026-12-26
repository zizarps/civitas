import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.core.db import SessionFactory, bind_organization
from app.core.maintenance import owner_session
from app.modules.audit.models import AuditLog
from app.modules.identity.models import Role
from app.modules.incidents.models import Incident, IncidentCategory
from tests.conftest import Tenant

STAFFED = {"municipal_admin", "security_director", "supervisor", "operator"}
MANAGERS = {"municipal_admin", "security_director", "supervisor"}
ROLES = [*STAFFED, "agent", "analyst", "auditor"]

READS = {
    "/operations/overview": STAFFED,
    "/operations/activity": STAFFED,
    "/incidents": set(ROLES),
    "/incidents/export.csv": MANAGERS | {"analyst"},
    "/resources": STAFFED,
    "/staff": STAFFED,
    "/shifts?date_from=2026-01-01T00:00:00Z&date_to=2026-01-08T00:00:00Z": STAFFED,
    "/community/summary": STAFFED | {"auditor"},
    "/community/requests": STAFFED | {"auditor"},
    "/community/recurring": STAFFED | {"auditor"},
    "/community/organizations": STAFFED | {"auditor"},
    "/community/departments": STAFFED | {"auditor"},
    "/community/meetings": STAFFED | {"auditor"},
    "/community/commitments": STAFFED | {"auditor"},
    "/analytics/summary": MANAGERS | {"analyst", "auditor"},
    "/geo/density": STAFFED | {"analyst", "auditor"},
    "/users": {"municipal_admin", "security_director", "auditor"},
    "/sessions": {"municipal_admin", "security_director", "auditor"},
    "/audit": {"municipal_admin", "security_director", "auditor"},
    "/organizations": set(),
}


@pytest.mark.parametrize("role", sorted(ROLES))
async def test_role_reads_only_its_modules(town: Tenant, role: str):
    client = await town.as_(role)
    for path, allowed in READS.items():
        status = (await client.get(path)).status_code
        assert status == (200 if role in allowed else 403), f"{role} {path}: {status}"


@pytest.mark.parametrize("role", ["agent", "analyst", "auditor"])
async def test_read_only_roles_cannot_write(town: Tenant, role: str):
    incident = await town.incident()
    client = await town.as_(role)
    path = f"/incidents/{incident['id']}"
    attempts = [
        ("POST", "/incidents", {}),
        ("PATCH", path, {"version": 1, "priority": "low"}),
        ("POST", f"{path}/status", {"version": 1, "status": "pending"}),
        ("POST", f"{path}/assignments", {"resource_id": str(town.units[0])}),
        ("POST", "/resources", {}),
        ("POST", "/shifts", {}),
        ("POST", "/users", {}),
        ("POST", "/community/departments", {"name": "x"}),
        ("POST", "/community/meetings", {}),
        ("POST", "/incident-categories", {"name": "x"}),
    ]
    for method, url, body in attempts:
        response = await client.request(method, url, json=body)
        assert response.status_code in (403, 422), f"{role} {method} {url}"
    unchanged = await (await town.as_("operator")).get(path)
    assert unchanged.json()["version"] == 1


async def test_another_town_is_invisible(town: Tenant, other_town: Tenant):
    incident = await town.incident()
    intruder = await other_town.as_("municipal_admin")
    path = f"/incidents/{incident['id']}"
    assert (await intruder.get(path)).status_code == 404
    assert (await intruder.patch(path, json={"version": 1})).status_code == 404
    assert (
        await intruder.post(f"{path}/assignments", json={"resource_id": str(other_town.units[0])})
    ).status_code == 404
    assert (
        await intruder.patch(f"/resources/{town.units[0]}", json={"name": "x"})
    ).status_code == 404
    assert (
        await intruder.patch(f"/users/{town.users['operator']}", json={"is_active": False})
    ).status_code == 404
    assert (await intruder.get("/incidents")).json()["total"] == 0
    found = (await intruder.get("/geo/search", params={"q": incident["code"]})).json()
    assert found == []


async def test_references_to_another_town_are_rejected(town: Tenant, other_town: Tenant):
    client = await town.as_("operator")
    response = await client.post(
        "/incidents",
        json={
            "category_id": str(other_town.category_id),
            "description": "x",
            "location": {"lng": -71.65, "lat": -35.45},
        },
    )
    assert response.status_code == 404
    incident = await town.incident()
    response = await client.post(
        f"/incidents/{incident['id']}/assignments",
        json={"resource_id": str(other_town.units[0])},
    )
    assert response.status_code == 404
    response = await client.patch(
        f"/incidents/{incident['id']}",
        json={"version": 1, "assignee_id": str(other_town.users["operator"])},
    )
    assert response.status_code == 404


async def test_database_hides_rows_without_a_tenant(town: Tenant, other_town: Tenant):
    """Row-level security holds even for a query that forgot its filter."""
    incident = await town.incident()
    unfiltered = select(Incident.code).where(text("true"))
    async with SessionFactory() as db:
        assert (await db.scalars(unfiltered)).all() == []
    async with SessionFactory() as db:
        await bind_organization(db, other_town.id)
        assert (await db.scalars(unfiltered)).all() == []
        db.add(IncidentCategory(organization_id=town.id, name="Intrusión"))
        with pytest.raises(DBAPIError, match="row-level security"):
            await db.flush()
    async with SessionFactory() as db:
        await bind_organization(db, town.id)
        assert (await db.scalars(unfiltered)).all() == [incident["code"]]
        await db.commit()
        # The scope survives into the session's next transaction.
        assert (await db.scalars(unfiltered)).all() == [incident["code"]]


async def test_audit_trail_cannot_be_rewritten(town: Tenant):
    await town.incident()
    for statement in ("UPDATE audit_logs SET action = 'x'", "DELETE FROM audit_logs"):
        async with SessionFactory() as db:
            await bind_organization(db, town.id)
            assert (await db.scalars(select(AuditLog))).first() is not None
            with pytest.raises(DBAPIError, match="permission denied"):
                await db.execute(text(statement))


async def test_nobody_grants_more_than_they_hold(town: Tenant):
    async with owner_session() as db:
        superadmin = (await db.scalars(select(Role).where(Role.key == "superadmin"))).one()
    admin = await town.as_("municipal_admin")
    offered = {role["key"] for role in (await admin.get("/roles")).json()}
    assert "superadmin" not in offered
    assert "agent" in offered
    response = await admin.patch(
        f"/users/{town.users['operator']}", json={"role_id": str(superadmin.id)}
    )
    assert response.status_code == 403
    response = await admin.patch(
        f"/users/{town.users['municipal_admin']}", json={"is_active": False}
    )
    assert response.json()["error"]["code"] == "own_account"


async def test_agent_reaches_only_incidents_of_their_unit(town: Tenant):
    mine, foreign = await town.incident(), await town.incident()
    operator, agent = await town.as_("operator"), await town.as_("agent")
    for incident, unit in ((mine, town.units[0]), (foreign, town.units[1])):
        response = await operator.post(
            f"/incidents/{incident['id']}/assignments", json={"resource_id": str(unit)}
        )
        assert response.status_code == 201
    visible = (await agent.get("/incidents")).json()
    assert [item["id"] for item in visible["items"]] == [mine["id"]]
    assert (await agent.get(f"/incidents/{foreign['id']}")).status_code == 404
    features = (await agent.get("/geo/incidents")).json()["features"]
    assert [feature["id"] for feature in features] == [mine["id"]]

    detail = (await operator.get(f"/incidents/{foreign['id']}")).json()
    response = await agent.post(
        f"/assignments/{detail['assignments'][0]['id']}/progress",
        json={"status": "acknowledged"},
    )
    assert response.status_code == 404
