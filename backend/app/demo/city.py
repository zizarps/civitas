"""The streets of a demo town: where things happen, their addresses and the routes.

The streets are real (OpenStreetMap, see devtools/extract_streets.py). What happens on them
is not. Addresses are always crossings, never house numbers, so that no fictional incident
points at someone's home.
"""

import heapq
import json
import math
import random
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from itertools import pairwise
from pathlib import Path

from app.demo.data import TOWNS, DemoTown

METRES_PER_DEGREE = 111_320.0
STREETS = Path(__file__).parent / "streets"

type LngLat = tuple[float, float]


@dataclass(frozen=True)
class Edge:
    start: int
    end: int
    metres: float
    name: str


@dataclass(frozen=True)
class Spot:
    position: LngLat
    address: str


def _contains(ring: list[LngLat], point: LngLat) -> bool:
    crossings = 0
    for (x1, y1), (x2, y2) in pairwise(ring):
        if (y1 > point[1]) != (y2 > point[1]):
            crossings += point[0] < x1 + (point[1] - y1) * (x2 - x1) / (y2 - y1)
    return crossings % 2 == 1


class City:
    def __init__(self, town: DemoTown) -> None:
        self.town = town
        self.scale = math.cos(math.radians(town.lat))
        data = json.loads((STREETS / f"{town.slug}.json").read_text(encoding="utf-8"))
        self.nodes: list[LngLat] = [(lng, lat) for lng, lat in data["nodes"]]
        self.sectors: dict[str, list[LngLat]] = {
            name: [(lng, lat) for lng, lat in ring] for name, ring in data["sectors"].items()
        }
        self.edges: list[Edge] = []
        self.links: dict[int, list[int]] = defaultdict(list)
        streets: dict[int, set[str]] = defaultdict(set)
        for start, end, name in data["edges"]:
            for node in (start, end):
                self.links[node].append(len(self.edges))
                if data["names"][name]:
                    streets[node].add(data["names"][name])
            length = self.metres(self.nodes[start], self.nodes[end])
            self.edges.append(Edge(start, end, length, data["names"][name]))

        self.crossings = [
            Spot(self.nodes[node], " con ".join(sorted(names)[:2]))
            for node, names in sorted(streets.items())
            if len(names) > 1
            and any(_contains(ring, self.nodes[node]) for ring in self.sectors.values())
        ]
        # Every sector has a spot that concentrates its incidents, some busier than others.
        demand = random.Random(f"demand:{town.slug}")
        hotspots = [self.spot_in(name, demand) for name in self.sectors]
        self.weights = [
            0.22
            + sum(
                weight * math.exp(-((self.metres(place.position, spot.position) / 420) ** 2) / 2)
                for weight, spot in zip((3, 5, 2, 2, 4, 3), hotspots, strict=True)
            )
            for place in self.crossings
        ]

    def metres(self, start: LngLat, end: LngLat) -> float:
        return math.hypot(
            (end[0] - start[0]) * METRES_PER_DEGREE * self.scale,
            (end[1] - start[1]) * METRES_PER_DEGREE,
        )

    def spot(self, rng: random.Random) -> Spot:
        """A crossing, with the address that matches it."""
        return rng.choices(self.crossings, weights=self.weights)[0]

    def spot_in(self, sector: str, rng: random.Random) -> Spot:
        ring = self.sectors[sector]
        return rng.choice([spot for spot in self.crossings if _contains(ring, spot.position)])

    def _along(self, edge: Edge, ratio: float) -> LngLat:
        (x1, y1), (x2, y2) = self.nodes[edge.start], self.nodes[edge.end]
        return x1 + (x2 - x1) * ratio, y1 + (y2 - y1) * ratio

    def _nearest(self, point: LngLat) -> tuple[Edge, float]:
        """The closest street, and how far along it the point falls."""
        best, best_distance = (self.edges[0], 0.0), math.inf
        for edge in self.edges:
            (x1, y1), (x2, y2) = self.nodes[edge.start], self.nodes[edge.end]
            ax, ay = (x2 - x1) * self.scale, y2 - y1
            px, py = (point[0] - x1) * self.scale, point[1] - y1
            ratio = max(0.0, min(1.0, (px * ax + py * ay) / (ax * ax + ay * ay)))
            distance = math.hypot(px - ax * ratio, py - ay * ratio)
            if distance < best_distance:
                best, best_distance = (edge, ratio), distance
        return best

    def route(self, start: LngLat, end: LngLat) -> list[LngLat]:
        """Shortest way along the streets (Dijkstra). Ends exactly at the destination."""
        origin, origin_ratio = self._nearest(start)
        target, target_ratio = self._nearest(end)
        first, last = self._along(origin, origin_ratio), self._along(target, target_ratio)
        if origin == target:
            return [first, last, end]
        costs = {
            origin.start: origin.metres * origin_ratio,
            origin.end: origin.metres * (1 - origin_ratio),
        }
        exits = {
            target.start: target.metres * target_ratio,
            target.end: target.metres * (1 - target_ratio),
        }
        previous: dict[int, int] = {}
        queue = [(cost, node) for node, cost in costs.items()]
        heapq.heapify(queue)
        done: set[int] = set()
        while queue and not exits.keys() <= done:
            cost, node = heapq.heappop(queue)
            if node in done:
                continue
            done.add(node)
            for number in self.links[node]:
                edge = self.edges[number]
                other = edge.end if edge.start == node else edge.start
                if cost + edge.metres < costs.get(other, math.inf):
                    costs[other] = cost + edge.metres
                    previous[other] = node
                    heapq.heappush(queue, (costs[other], other))
        node = min(exits, key=lambda item: costs[item] + exits[item])
        path = [node]
        while path[-1] in previous:
            path.append(previous[path[-1]])
        return [first, *(self.nodes[item] for item in reversed(path)), last, end]


@lru_cache
def city(slug: str) -> City:
    return City(next(town for town in TOWNS if town.slug == slug))
