import asyncio
import json
import socket
from collections.abc import AsyncIterator

import pytest
import uvicorn
import websockets
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Connection

from app.core.maintenance import owner_session
from app.demo.data import TOWNS
from app.demo.seed import sector_polygons, seed_demo
from app.demo.simulator import Simulator, step
from app.main import app
from app.models import Base
from tests.conftest import Tenant


@pytest.fixture
async def server() -> AsyncIterator[str]:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    instance = uvicorn.Server(uvicorn.Config(app, port=port, log_level="warning", lifespan="off"))
    from app.realtime import hub

    tasks = [asyncio.create_task(instance.serve()), asyncio.create_task(hub.run())]
    while not instance.started:
        await asyncio.sleep(0.02)
    await asyncio.sleep(0.3)  # Lets the hub subscribe.
    yield f"ws://127.0.0.1:{port}/api/v1/ws"
    instance.should_exit = True
    await tasks[0]
    tasks[1].cancel()
    await asyncio.gather(tasks[1], return_exceptions=True)


async def connect(url: str, town: Tenant, role: str, origin: str = "http://test"):
    client = await town.as_(role)
    cookie = f"civitas_session={client.cookies['civitas_session']}"
    return await websockets.connect(url, origin=origin, additional_headers={"Cookie": cookie})


async def received(socket: websockets.ClientConnection, seconds: float = 0.7) -> list[str]:
    types: list[str] = []
    try:
        async with asyncio.timeout(seconds):
            async for raw in socket:
                types.append(json.loads(raw)["type"])
    except TimeoutError:
        pass
    return types


async def test_events_reach_only_authorized_clients(server: str, town: Tenant, other_town: Tenant):
    operator = await connect(server, town, "operator")
    analyst = await connect(server, town, "analyst")
    outsider = await connect(server, other_town, "operator")
    incident = await town.incident()
    client = await town.as_("operator")
    await client.post(
        f"/incidents/{incident['id']}/assignments", json={"resource_id": str(town.units[0])}
    )
    seen = await asyncio.gather(received(operator), received(analyst), received(outsider))
    assert set(seen[0]) == {"incident.created", "incident.updated", "resource.updated"}
    assert set(seen[1]) == {"incident.created", "incident.updated"}  # No access to units.
    assert seen[2] == []
    for connection in (operator, analyst, outsider):
        await connection.close()


async def test_socket_requires_session_and_origin(server: str, town: Tenant):
    with pytest.raises(websockets.InvalidStatus):
        await websockets.connect(server, origin="http://test")
    with pytest.raises(websockets.InvalidStatus):
        await connect(server, town, "operator", origin="https://evil.example")


async def test_models_match_the_migrations():
    def compare(connection: Connection) -> list[object]:
        context = MigrationContext.configure(
            connection,
            opts={
                "include_name": lambda name, kind, _: (
                    kind != "table" or name in Base.metadata.tables
                ),
                # Spatial and policy indexes are written by hand in 0002.
                "include_object": lambda _, name, kind, *__: (
                    not (kind == "index" and name.startswith("gix_"))
                ),
            },
        )
        return compare_metadata(context, Base.metadata)

    async with owner_session() as db:
        differences = await (await db.connection()).run_sync(compare)
    assert differences == []


def test_step_stops_at_the_target():
    position, left = step((-71.65, -35.45), (-71.64, -35.45), 100)
    assert -71.65 < position[0] < -71.64
    assert 780 < left < 830
    assert step((-71.65, -35.45), (-71.6501, -35.45), 100) == ((-71.6501, -35.45), 0.0)


async def test_demo_can_be_seeded_twice_and_simulated(town: Tenant):
    import random

    assert len(sector_polygons(TOWNS[0], random.Random(1))) == 6
    await seed_demo()
    await seed_demo()
    simulator = Simulator(TOWNS[0])
    simulator.next_incident = simulator.next_incident.replace(year=2000)
    for _ in range(5):
        await simulator.tick()
    # Real organizations are untouched by a demo reset.
    assert (await (await town.as_("operator")).get("/auth/me")).status_code == 200
