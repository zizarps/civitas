import random
from collections import Counter
from itertools import pairwise

import pytest

from app.demo.city import City, _contains, city
from app.demo.data import TOWNS
from app.demo.simulator import advance


@pytest.fixture(params=[town.slug for town in TOWNS])
def place(request: pytest.FixtureRequest) -> City:
    return city(request.param)


def test_addresses_are_crossings_inside_the_sectors(place: City):
    assert len(place.sectors) == 6
    assert len(place.crossings) > 200
    for spot in place.crossings:
        # A house number would point at a real home.
        assert " con " in spot.address


def test_demand_reaches_every_sector(place: City):
    rng = random.Random(3)
    drawn = Counter(place.spot(rng).position for _ in range(600))
    for ring in place.sectors.values():
        assert sum(count for point, count in drawn.items() if _contains(ring, point)) > 20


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


def test_every_sector_has_addresses(place: City):
    found = {name: place.spot_in(name, random.Random(6)).address for name in place.sectors}
    assert len(set(found.values())) == len(place.sectors)
