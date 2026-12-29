import asyncio
from typing import Any

from httpx import AsyncClient

from tests.conftest import Tenant


async def assign(client: AsyncClient, incident: dict[str, Any], unit: object) -> Any:
    return await client.post(
        f"/incidents/{incident['id']}/assignments", json={"resource_id": str(unit)}
    )


async def unit_status(client: AsyncClient, index: int) -> str:
    return (await client.get("/resources")).json()[index]["status"]


async def test_full_attention_cycle(town: Tenant):
    operator, agent = await town.as_("operator"), await town.as_("agent")
    incident = await town.incident()
    nearest = (await operator.get(f"/incidents/{incident['id']}/candidates")).json()
    assert [item["code"] for item in nearest] == ["M-1", "M-2", "M-3"]
    assert 850 < nearest[0]["distance_m"] < 960

    detail = (await assign(operator, incident, town.units[0])).json()
    assert detail["status"] == "assigned"
    inbox = (await agent.get("/notifications")).json()
    assert inbox["unread"] == 1
    assert inbox["items"][0]["incident_id"] == incident["id"]

    progress = f"/assignments/{detail['assignments'][0]['id']}/progress"
    for step in ("acknowledged", "en_route", "on_scene"):
        assert (await agent.post(progress, json={"status": step})).status_code == 200
    detail = (await operator.get(f"/incidents/{incident['id']}")).json()
    assert detail["status"] == "in_progress"
    assert detail["attended_at"]
    assert await unit_status(operator, 0) == "on_scene"

    assert (await agent.post(progress, json={"status": "completed"})).status_code == 200
    assert await unit_status(operator, 0) == "available"
    assert (await agent.get(f"/incidents/{incident['id']}")).status_code == 404
    # A person decides that the incident is resolved, not the unit leaving.
    detail = (await operator.get(f"/incidents/{incident['id']}")).json()
    assert detail["status"] == "in_progress"


async def test_two_operators_cannot_take_the_same_unit(town: Tenant):
    first, second = await town.incident(), await town.incident()
    operator, supervisor = await town.as_("operator"), await town.as_("supervisor")
    responses = await asyncio.gather(
        assign(operator, first, town.units[0]), assign(supervisor, second, town.units[0])
    )
    assert sorted(response.status_code for response in responses) == [201, 409]


async def test_steps_do_not_go_backwards(town: Tenant):
    operator = await town.as_("operator")
    detail = (await assign(operator, await town.incident(), town.units[0])).json()
    progress = f"/assignments/{detail['assignments'][0]['id']}/progress"
    await operator.post(progress, json={"status": "on_scene"})
    response = await operator.post(progress, json={"status": "en_route"})
    assert response.json()["error"]["code"] == "invalid_transition"


async def test_releasing_the_only_unit_returns_the_incident_to_the_queue(town: Tenant):
    operator = await town.as_("operator")
    detail = (await assign(operator, await town.incident(), town.units[0])).json()
    assignment = detail["assignments"][0]["id"]
    await operator.post(f"/assignments/{assignment}/progress", json={"status": "released"})
    detail = (await operator.get(f"/incidents/{detail['id']}")).json()
    assert detail["status"] == "pending"
    assert await unit_status(operator, 0) == "available"


async def test_failed_reassignment_keeps_the_current_unit(town: Tenant):
    operator = await town.as_("operator")
    await assign(operator, await town.incident(), town.units[1])
    detail = (await assign(operator, await town.incident(), town.units[0])).json()
    path = f"/assignments/{detail['assignments'][0]['id']}/reassign"
    body = {"resource_id": str(town.units[1]), "reason": "Más cerca"}
    assert (await operator.post(path, json=body)).status_code == 409
    assert await unit_status(operator, 0) == "assigned"
    body["resource_id"] = str(town.units[2])
    detail = (await operator.post(path, json=body)).json()
    assert detail["status"] == "assigned"
    active = [item["resource"]["code"] for item in detail["assignments"] if not item["ended_at"]]
    assert active == ["M-3"]
    assert await unit_status(operator, 0) == "available"


async def test_closing_an_incident_frees_its_units(town: Tenant):
    operator = await town.as_("operator")
    detail = (await assign(operator, await town.incident(), town.units[0])).json()
    response = await operator.post(
        f"/incidents/{detail['id']}/status",
        json={"version": detail["version"], "status": "cancelled", "reason": "Llamada duplicada"},
    )
    assert response.json()["assignments"][0]["status"] == "released"
    assert await unit_status(operator, 0) == "available"
    history = [event["kind"] for event in response.json()["timeline"]]
    assert "unit_released" in history
    latest = (await operator.get("/operations/activity")).json()[0]
    assert latest["title"] == detail["category"]["name"]


async def test_busy_unit_cannot_be_sent_to_maintenance(town: Tenant):
    operator, supervisor = await town.as_("operator"), await town.as_("supervisor")
    await assign(operator, await town.incident(), town.units[0])
    path = f"/resources/{town.units[0]}"
    response = await supervisor.patch(path, json={"status": "maintenance"})
    assert response.json()["error"]["code"] == "resource_busy"


async def test_odometer_only_grows(town: Tenant):
    operator = await town.as_("operator")
    path = f"/resources/{town.units[0]}/logs"
    body = {"kind": "odometer", "message": "Fin de turno", "odometer_km": 900}
    assert (await operator.post(path, json=body)).json()["error"]["code"] == "odometer_backwards"
    body["odometer_km"] = 1050
    assert (await operator.post(path, json=body)).status_code == 201
    assert (await operator.get("/resources")).json()[0]["odometer_km"] == 1050
