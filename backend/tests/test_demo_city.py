import random
from itertools import pairwise

import pytest

from app.demo.city import City, city
from app.demo.data import TOWNS
from app.demo.simulator import advance
from tests.conftest import Tenant


@pytest.fixture(params=[town.slug for town in TOWNS])
def place(request: pytest.FixtureRequest) -> City:
    return city(request.param)


def test_every_process_draws_the_same_town(place: City):
    assert City(place.town).features() == place.features()


def test_routes_follow_streets_and_reach_the_destination(place: City):
    rng = random.Random(4)
    streets = {frozenset((place.nodes[e.start], place.nodes[e.end])) for e in place.edges}
    for _ in range(25):
        start, end = place.spot(rng).position, place.spot(rng).position
        path = place.route(start, end)
        assert path[-1] == end
        assert place.metres(path[0], start) < 1
        # Between the first and last corner, every step is a street.
        for step in pairwise(path[1:-2]):
            assert frozenset(step) in streets
        length = sum(place.metres(a, b) for a, b in pairwise(path))
        assert length >= place.metres(start, end) - 1


def test_units_advance_the_given_distance_and_arrive(place: City):
    rng = random.Random(5)
    path = place.route(place.spot(rng).position, place.spot(rng).position)
    total, travelled, end = sum(place.metres(a, b) for a, b in pairwise(path)), 0.0, path[-1]
    position = path[0]
    while path:
        position, path = advance(place, path, 50)
        travelled += 50
    assert position == end
    assert total <= travelled < total + 51


async def test_real_municipalities_keep_the_real_map(town: Tenant):
    client = await town.as_("operator")
    response = await client.get("/geo/base-map")
    assert response.status_code == 200
    assert response.json() is None
