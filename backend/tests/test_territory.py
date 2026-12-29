from sqlalchemy import func, select

from app.core.maintenance import owner_session
from app.modules.geo.models import Sector
from tests.conftest import Tenant

# The test sector is a square around -71.65, -35.45. This one covers part of it.
WEST, EAST, SOUTH, NORTH = -71.62, -71.50, -35.46, -35.44


def box(west: float, east: float, south: float = SOUTH, north: float = NORTH):
    corners = [(west, south), (east, south), (east, north), (west, north)]
    return [{"lng": lng, "lat": lat} for lng, lat in corners]


async def overlap(town: Tenant) -> float:
    async with owner_session() as db:
        first, second = Sector.__table__.alias(), Sector.__table__.alias()
        return await db.scalar(
            select(
                func.coalesce(
                    func.sum(func.ST_Area(func.ST_Intersection(first.c.geom, second.c.geom))), 0
                )
            ).where(
                first.c.organization_id == town.id,
                second.c.organization_id == town.id,
                first.c.id < second.c.id,
            )
        )


async def test_a_sector_is_trimmed_to_its_neighbours_and_receives_incidents(town: Tenant):
    admin = await town.as_("municipal_admin")
    body = {"name": "Oriente", "code": "S2", "boundary": box(WEST, EAST)}
    response = await admin.post("/geo/sectors", json=body)
    assert response.status_code == 201, response.text
    sector = response.json()
    assert sector["trimmed_by"] == ["Centro"]
    assert await overlap(town) < 1e-9

    incident = await town.incident(location={"lng": -71.51, "lat": -35.45})
    assert incident["sector"]["name"] == "Oriente"

    repeated = await admin.post("/geo/sectors", json=body)
    assert repeated.status_code == 409
    assert repeated.json()["error"]["details"] == {"field": "code"}
    inside = {"name": "Dentro", "code": "S3", "boundary": box(-71.652, -71.648, -35.452, -35.448)}
    taken = await admin.post("/geo/sectors", json=inside)
    assert taken.json()["error"]["code"] == "sector_taken"


async def test_a_boundary_cannot_cross_itself(town: Tenant):
    admin = await town.as_("municipal_admin")
    first, second, third, fourth = box(-71.50, -71.48)
    for boundary in ([first, third, second, fourth], [first, first, first]):
        response = await admin.post(
            "/geo/sectors", json={"name": "Nudo", "code": "S9", "boundary": boundary}
        )
        assert response.status_code == 400, response.text
        assert response.json()["error"]["code"] == "invalid_boundary"


async def test_an_archived_sector_keeps_its_incidents_and_can_return(town: Tenant):
    admin = await town.as_("municipal_admin")
    before = await town.incident()
    path = f"/geo/sectors/{town.sector_id}"
    response = await admin.patch(path, json={"is_active": False})
    assert response.json()["properties"]["is_active"] is False

    operator = await town.as_("operator")
    kept = (await operator.get(f"/incidents/{before['id']}")).json()
    assert kept["sector"]["name"] == "Centro"
    assert (await town.incident())["sector"] is None
    assert (await operator.get("/geo/search", params={"q": "Centro"})).json() == []

    # Its place was partly taken in the meantime.
    body = {"name": "Oriente", "code": "S2", "boundary": box(WEST, EAST)}
    assert (await admin.post("/geo/sectors", json=body)).json()["trimmed_by"] == []
    restored = await admin.patch(path, json={"is_active": True})
    assert restored.json()["trimmed_by"] == ["Oriente"]
    assert await overlap(town) < 1e-9
    assert (await town.incident())["sector"]["name"] == "Centro"


async def test_places_are_created_moved_and_deleted(town: Tenant):
    admin = await town.as_("municipal_admin")
    created = await admin.post(
        "/geo/points-of-interest",
        json={
            "name": "Escuela Norte",
            "kind": "school",
            "address": "Uno con Dos",
            "location": {"lng": -71.65, "lat": -35.45},
        },
    )
    assert created.status_code == 201, created.text
    path = f"/geo/points-of-interest/{created.json()['id']}"
    moved = await admin.patch(
        path, json={"location": {"lng": -71.64, "lat": -35.44}, "address": None}
    )
    assert moved.json()["geometry"]["coordinates"] == [-71.64, -35.44]
    assert moved.json()["properties"]["address"] is None
    assert (await admin.patch(path, json={"name": None})).status_code == 400
    assert (await admin.delete(path)).status_code == 204
    assert (await admin.get("/geo/points-of-interest")).json()["features"] == []
    audit = (await admin.get("/audit", params={"action": "place."})).json()
    assert [item["action"] for item in audit["items"]] == [
        "place.deleted",
        "place.updated",
        "place.created",
    ]


async def test_only_those_in_charge_draw_and_only_their_own_town(town: Tenant, other_town: Tenant):
    path = f"/geo/sectors/{town.sector_id}"
    for role in ("supervisor", "operator", "agent", "analyst", "auditor"):
        client = await town.as_(role)
        assert (await client.patch(path, json={"name": "X"})).status_code == 403
    director = await town.as_("security_director")
    assert (await director.patch(path, json={"name": "Centro cívico"})).status_code == 200
    stranger = await other_town.as_("municipal_admin")
    assert (await stranger.patch(path, json={"name": "X"})).status_code == 404
