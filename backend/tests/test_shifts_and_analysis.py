import asyncio

from tests.conftest import INSIDE, Tenant


def shift(town: Tenant, start: str, end: str) -> dict[str, str]:
    return {"staff_id": str(town.staff_id), "starts_at": start, "ends_at": end}


async def test_overlapping_shift_is_refused(town: Tenant):
    client = await town.as_("supervisor")
    morning = shift(town, "2027-03-01T11:00:00Z", "2027-03-01T19:00:00Z")
    created = await client.post("/shifts", json=morning)
    assert created.status_code == 201
    crossing = shift(town, "2027-03-01T18:00:00Z", "2027-03-02T02:00:00Z")
    response = await client.post("/shifts", json=crossing)
    assert response.status_code == 409
    assert response.json()["error"]["details"]["ends_at"].startswith("2027-03-01T19:00")
    # Consecutive shifts touch without overlapping.
    after = shift(town, "2027-03-01T19:00:00Z", "2027-03-02T03:00:00Z")
    assert (await client.post("/shifts", json=after)).status_code == 201
    # Editing a shift does not conflict with itself.
    morning["starts_at"] = "2027-03-01T12:00:00Z"
    path = f"/shifts/{created.json()['id']}"
    assert (await client.put(path, json=morning)).status_code == 200


async def test_simultaneous_bookings_leave_one_shift(town: Tenant):
    clients = [await town.as_("supervisor"), await town.as_("municipal_admin")]
    body = shift(town, "2027-04-01T11:00:00Z", "2027-04-01T19:00:00Z")
    responses = await asyncio.gather(*(client.post("/shifts", json=body) for client in clients))
    assert sorted(response.status_code for response in responses) == [201, 409]


async def test_shift_rules(town: Tenant):
    supervisor, operator = await town.as_("supervisor"), await town.as_("operator")
    too_long = shift(town, "2027-05-01T00:00:00Z", "2027-05-02T00:00:00Z")
    response = await supervisor.post("/shifts", json=too_long)
    assert response.json()["error"]["code"] == "invalid_duration"
    valid = shift(town, "2027-05-01T00:00:00Z", "2027-05-01T08:00:00Z")
    assert (await operator.post("/shifts", json=valid)).status_code == 403


async def test_density_withholds_cells_with_few_incidents(town: Tenant):
    client = await town.as_("supervisor")
    await town.incident()
    await town.incident()
    assert (await client.get("/geo/density")).json()["features"] == []
    await town.incident()
    features = (await client.get("/geo/density")).json()["features"]
    assert [feature["properties"]["total"] for feature in features] == [3]
    assert features[0]["geometry"]["type"] == "Polygon"


async def test_summary_counts_the_period(town: Tenant):
    first = await town.incident()
    await town.incident(location={"lng": -70, "lat": -33})
    operator, analyst = await town.as_("operator"), await town.as_("analyst")
    await operator.post(
        f"/incidents/{first['id']}/status",
        json={"version": 1, "status": "resolved", "reason": "Listo"},
    )
    summary = (await analyst.get("/analytics/summary")).json()
    assert summary["current"]["reported"] == 2
    assert summary["current"]["resolved"] == 1
    assert summary["current"]["open"] == 1
    assert summary["current"]["minutes_to_close"] is not None
    assert summary["previous"]["reported"] == 0
    assert len(summary["by_day"]) == 30
    assert sum(day["reported"] for day in summary["by_day"]) == 2
    assert {row["name"] for row in summary["by_sector"]} == {"Centro", "Fuera de sectores"}
    assert sum(cell["total"] for cell in summary["by_hour"]) == 2


async def test_overview_reports_live_state(town: Tenant):
    await town.incident(priority="critical", location=INSIDE)
    supervisor = await town.as_("supervisor")
    overview = (await supervisor.get("/operations/overview")).json()
    assert overview["unassigned"] == 1
    assert overview["by_priority"]["critical"] == 1
    assert overview["resources"] == {"available": 3}
    assert overview["staff_on_duty"] == 1
    inbox = (await supervisor.get("/notifications")).json()
    assert inbox["items"][0]["kind"] == "critical_incident"
    await supervisor.put(
        "/notifications/preferences", json={"muted": ["critical_incident"], "email": []}
    )
    await supervisor.post("/notifications/read")
    await town.incident(priority="critical")
    assert (await supervisor.get("/notifications")).json()["unread"] == 0
