from datetime import timedelta
from typing import Any

from httpx import AsyncClient

from app.core.db import utcnow
from tests.conftest import Tenant

LIGHTING = {
    "kind": "infrastructure",
    "topic": "lighting",
    "subject": "Luminaria apagada",
    "description": "La cuadra queda a oscuras.",
}


async def ask(client: AsyncClient, **values: Any) -> dict[str, Any]:
    response = await client.post("/community/requests", json={**LIGHTING, **values})
    assert response.status_code == 201, response.text
    return response.json()


async def department(client: AsyncClient, name: str = "Alumbrado") -> str:
    response = await client.post("/community/departments", json={"name": name})
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def move(client: AsyncClient, request: dict[str, Any], status: str, **values: Any) -> Any:
    return await client.post(
        f"/community/requests/{request['id']}/status",
        json={"status": status, "version": request["version"], **values},
    )


async def test_request_goes_from_registration_to_survey(town: Tenant):
    client = await town.as_("operator")
    request = await ask(client, sector_id=str(town.sector_id))
    assert request["code"].endswith("-00001")
    assert request["sector"]["name"] == "Centro"

    assert (await move(client, request, "referred")).json()["error"]["code"] == (
        "department_required"
    )
    office = await department(client)
    request = (await move(client, request, "referred", department_id=office)).json()
    assert request["department"]["name"] == "Alumbrado"
    again = await move(client, request, "referred", department_id=office)
    assert again.json()["error"]["code"] == "same_department"

    path = f"/community/requests/{request['id']}/satisfaction"
    early = await client.put(path, json={"version": request["version"], "score": 5})
    assert early.json()["error"]["code"] == "not_resolved"
    assert (await move(client, request, "resolved")).json()["error"]["code"] == "message_required"
    request = (await move(client, request, "resolved", message="Reparada")).json()
    assert request["closed_at"] is not None
    assert (
        await client.put(path, json={"version": request["version"], "score": 6})
    ).status_code == 422
    request = (await client.put(path, json={"version": request["version"], "score": 4})).json()
    summary = (await client.get("/community/summary")).json()
    assert summary["satisfaction"] == 4
    assert summary["open_requests"] == 0

    # Reopening clears the result, but the history keeps it.
    request = (await move(client, request, "in_progress")).json()
    assert (request["resolution"], request["satisfaction"], request["closed_at"]) == (None,) * 3
    assert "Reparada" in [event["message"] for event in request["timeline"]]


async def test_stale_changes_are_refused(town: Tenant):
    client = await town.as_("operator")
    request = await ask(client)
    body = {**LIGHTING, "subject": "Dos luminarias", "version": 1}
    path = f"/community/requests/{request['id']}"
    changed = (await client.put(path, json=body)).json()
    assert changed["version"] == 2
    assert changed["timeline"][0]["details"] == {"fields": ["subject"]}
    response = await client.put(path, json={**body, "subject": "Tres"})
    assert response.status_code == 409
    assert response.json()["error"]["details"]["current_version"] == 2


async def test_only_infrastructure_has_a_topic(town: Tenant):
    client = await town.as_("operator")
    for change in ({"topic": None}, {"kind": "assistance"}):
        response = await client.post("/community/requests", json={**LIGHTING, **change})
        assert response.status_code == 422


async def test_recurring_problems_need_three_reports_in_a_sector(town: Tenant):
    client = await town.as_("operator")
    sector = str(town.sector_id)
    for _ in range(2):
        await ask(client, sector_id=sector)
    await ask(client)
    assert (await client.get("/community/recurring")).json() == []
    await ask(client, sector_id=sector)
    [problem] = (await client.get("/community/recurring")).json()
    assert (problem["topic"], problem["sector"]["name"]) == ("lighting", "Centro")
    assert (problem["total"], problem["open"]) == (3, 3)


async def test_commitments_fall_overdue_and_can_be_met(town: Tenant):
    client = await town.as_("supervisor")
    office, request = await department(client), await ask(client)
    yesterday = (utcnow() - timedelta(days=2)).date().isoformat()
    created = await client.post(
        "/community/commitments",
        json={
            "description": "Reponer foco",
            "due_on": yesterday,
            "department_id": office,
            "request_id": request["id"],
        },
    )
    assert created.status_code == 201, created.text
    detail = (await client.get(f"/community/requests/{request['id']}")).json()
    assert detail["commitments"][0]["description"] == "Reponer foco"
    assert detail["timeline"][0]["kind"] == "commitment"
    assert (await client.get("/community/summary")).json()["overdue_commitments"] == 1
    path = f"/community/commitments/{created.json()['id']}"
    done = (await client.patch(path, json={"completed": True, "completion_note": "Hecho"})).json()
    assert done["completed_at"] is not None
    assert (await client.get("/community/summary")).json()["overdue_commitments"] == 0
    assert (await client.get("/community/commitments")).json() == []
    reopened = (await client.patch(path, json={"completed": False})).json()
    assert reopened["completion_note"] is None


async def test_minutes_wait_until_the_meeting_is_held(town: Tenant):
    client = await town.as_("supervisor")
    body = {
        "kind": "meeting",
        "title": "Plan de iluminación",
        "place": "Sede vecinal",
        "starts_at": (utcnow() + timedelta(days=1)).isoformat(),
        "minutes": "Acta",
    }
    response = await client.post("/community/meetings", json=body)
    assert response.json()["error"]["code"] == "not_held_yet"
    del body["minutes"]
    meeting = (await client.post("/community/meetings", json=body)).json()
    assert [item["id"] for item in (await client.get("/community/meetings")).json()] == [
        meeting["id"]
    ]
    body |= {
        "starts_at": (utcnow() - timedelta(days=1)).isoformat(),
        "minutes": "Acta",
        "attendance": 20,
    }
    path = f"/community/meetings/{meeting['id']}"
    assert (await client.put(path, json=body)).json()["attendance"] == 20
    past = (await client.get("/community/meetings", params={"when": "past"})).json()
    assert past[0]["minutes"] == "Acta"


async def test_duplicate_names_and_inactive_departments(town: Tenant):
    client = await town.as_("supervisor")
    office, request = await department(client), await ask(client)
    response = await client.post("/community/departments", json={"name": "Alumbrado"})
    assert response.json()["error"]["code"] == "duplicate_name"
    await client.patch(f"/community/departments/{office}", json={"is_active": False})
    response = await move(client, request, "referred", department_id=office)
    assert response.json()["error"]["code"] == "inactive_department"


async def test_another_town_cannot_reach_or_reference_records(town: Tenant, other_town: Tenant):
    client, intruder = await town.as_("supervisor"), await other_town.as_("municipal_admin")
    request, office = await ask(client), await department(client)
    path = f"/community/requests/{request['id']}"
    assert (await intruder.get(path)).status_code == 404
    assert (await move(intruder, request, "in_progress")).status_code == 404
    assert (await intruder.get("/community/requests")).json()["total"] == 0
    foreign = await ask(intruder)
    assert (await move(intruder, foreign, "referred", department_id=office)).status_code == 404
    response = await intruder.post(
        "/community/requests", json={**LIGHTING, "sector_id": str(town.sector_id)}
    )
    assert response.status_code == 404
    response = await intruder.post(
        "/community/commitments",
        json={"description": "x", "due_on": "2027-01-01", "department_id": office},
    )
    assert response.status_code == 404
