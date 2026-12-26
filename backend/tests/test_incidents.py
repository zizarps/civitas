import asyncio
import csv
import io

from tests.conftest import INSIDE, Tenant


async def test_creation_derives_sector_priority_and_number(town: Tenant):
    first = await town.incident(subcategory_id=str(town.subcategory_id))
    second = await town.incident(location={"lng": -70.0, "lat": -33.0})
    assert first["sector"]["name"] == "Centro"
    assert first["priority"] == "medium"
    assert first["status"] == "received"
    assert first["timeline"][0]["kind"] == "created"
    assert second["sector"] is None
    assert int(second["code"][-6:]) == int(first["code"][-6:]) + 1


async def test_concurrent_creation_never_repeats_a_number(town: Tenant):
    await town.as_("operator")
    created = await asyncio.gather(*(town.incident() for _ in range(8)))
    assert len({incident["code"] for incident in created}) == 8


async def test_invalid_input_is_explained(town: Tenant):
    client = await town.as_("operator")
    response = await client.post(
        "/incidents",
        json={
            "category_id": str(town.category_id),
            "description": "  ",
            "location": {"lng": 200, "lat": 0},
            "status": "resolved",
        },
    )
    assert response.status_code == 422
    fields = {item["field"] for item in response.json()["error"]["details"]}
    assert fields == {"description", "location.lng", "status"}


async def test_stale_update_is_refused(town: Tenant):
    incident = await town.incident()
    client = await town.as_("operator")
    path = f"/incidents/{incident['id']}"
    assert (await client.patch(path, json={"version": 1, "priority": "high"})).status_code == 200
    response = await client.patch(path, json={"version": 1, "priority": "low"})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "stale_version"
    current = (await client.get(path)).json()
    assert current["priority"] == "high"
    assert current["timeline"][0]["details"]["priority"] == ["medium", "high"]


async def test_moving_an_incident_updates_its_sector(town: Tenant):
    incident = await town.incident(location={"lng": -70.0, "lat": -33.0})
    client = await town.as_("operator")
    response = await client.patch(
        f"/incidents/{incident['id']}", json={"version": 1, "location": INSIDE}
    )
    assert response.json()["sector"]["name"] == "Centro"


async def test_closing_needs_a_reason_and_can_be_reopened(town: Tenant):
    incident = await town.incident()
    client = await town.as_("operator")
    path = f"/incidents/{incident['id']}/status"
    response = await client.post(path, json={"version": 1, "status": "resolved"})
    assert response.json()["error"]["code"] == "reason_required"
    response = await client.post(
        path, json={"version": 1, "status": "resolved", "reason": "Reparada"}
    )
    closed = response.json()
    assert closed["closure_reason"] == "Reparada"
    assert closed["closed_at"]
    response = await client.patch(
        f"/incidents/{incident['id']}", json={"version": 2, "priority": "low"}
    )
    assert response.json()["error"]["code"] == "incident_closed"
    response = await client.post(
        path, json={"version": 2, "status": "pending", "reason": "Volvió a fallar"}
    )
    assert response.json()["closed_at"] is None


async def test_assigned_status_is_only_reached_through_dispatch(town: Tenant):
    incident = await town.incident()
    client = await town.as_("operator")
    response = await client.post(
        f"/incidents/{incident['id']}/status", json={"version": 1, "status": "assigned"}
    )
    assert response.json()["error"]["code"] == "invalid_transition"


async def test_filters_and_literal_search(town: Tenant):
    await town.incident(description="Descuento 100% falso", priority="high")
    await town.incident(description="Descuento 100 pesos")
    client = await town.as_("operator")
    result = (await client.get("/incidents", params={"q": "100%"})).json()
    assert result["total"] == 1
    result = (await client.get("/incidents", params={"priority": ["high", "low"]})).json()
    assert result["total"] == 1
    result = (await client.get("/incidents", params={"sort": "priority", "size": 1})).json()
    assert result["items"][0]["priority"] == "high"
    assert result["total"] == 2


async def test_export_neutralizes_formulas(town: Tenant):
    await town.incident(description='=HYPERLINK("http://evil.example")')
    client = await town.as_("supervisor")
    response = await client.get("/incidents/export.csv")
    rows = list(csv.DictReader(io.StringIO(response.text.removeprefix("\ufeff"))))
    assert rows[0]["descripcion"].startswith("'=")
    assert rows[0]["longitud"] == "-71.650000"


async def test_attachment_type_comes_from_the_content(town: Tenant):
    incident = await town.incident()
    client = await town.as_("operator")
    path = f"/incidents/{incident['id']}/attachments"
    disguised = {"file": ("photo.png", b"<script>alert(1)</script>", "image/png")}
    assert (await client.post(path, files=disguised)).json()["error"]["code"] == "file_type"

    content = b"\x89PNG\r\n\x1a\n" + b"0" * 32
    response = await client.post(path, files={"file": ("../../foto <1>.png", content)})
    assert response.status_code == 201
    attachment = response.json()
    assert "/" not in attachment["filename"]
    download = await client.get(f"{path}/{attachment['id']}")
    assert download.content == content
    assert download.headers["content-disposition"].startswith("attachment")
    other = await town.incident()
    wrong_parent = await client.get(f"/incidents/{other['id']}/attachments/{attachment['id']}")
    assert wrong_parent.status_code == 404
