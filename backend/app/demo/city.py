"""An invented town: its streets, landscape, addresses and routes.

Everything derives from the town's name, so every process draws the same map without
storing it. Plans are made in metres on a straight grid and then bent, which keeps
streets connected while avoiding a perfect chessboard.
"""

import heapq
import math
import random
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from itertools import pairwise
from typing import Any

from app.demo.data import AVENUES, STREET_WORDS, TOWNS, DemoTown

METRES_PER_DEGREE = 111_320.0
COLUMNS = (0, 930, 1810, 2860, 3780, 4720, 5700)  # Where avenues run, in metres.
ROWS = (0, 760, 1620, 2400, 3230, 3990, 4760)
WIDTH, HEIGHT = COLUMNS[-1], ROWS[-1]
COUNTRYSIDE = 9000  # How far the landscape continues past the town, in metres.
CENTER_BLOCK = (2, 2)

type LngLat = tuple[float, float]
type Plan = tuple[float, float]  # Metres on the straight grid.


@dataclass(frozen=True)
class Edge:
    start: int
    end: int
    street: str
    metres: float
    number: int  # House number where the edge begins.


@dataclass(frozen=True)
class Spot:
    position: LngLat
    address: str


def _span(start: float, end: float, parts: int) -> list[float]:
    return [start + (end - start) * index / parts for index in range(parts + 1)]


class City:
    def __init__(self, town: DemoTown) -> None:
        self.town = town
        self.rng = random.Random(f"city:{town.slug}")
        self.phases = [self.rng.uniform(0, math.tau) for _ in range(6)]
        self.tilt = math.radians(self.rng.choice((-1, 1)) * self.rng.uniform(5, 11))
        self.scale = math.cos(math.radians(town.lat))

        self.nodes: list[LngLat] = []
        self.edges: list[Edge] = []
        self.links: dict[int, list[int]] = defaultdict(list)
        self.lines: list[tuple[str, str, list[Plan]]] = []  # Class, name, points.
        self.areas: list[tuple[str, list[Plan]]] = []

        self._streets()
        self._landscape()  # Drawn last: the river crosses parks, not the other way round.
        self._network()

        spots = random.Random(f"demand:{town.slug}")
        self.hotspots = [
            self.place((spots.uniform(0.14, 0.86) * WIDTH, spots.uniform(0.14, 0.86) * HEIGHT))
            for _ in range(5)
        ]
        self.weights = [self._demand(edge) for edge in self.edges]

    # Geometry

    def place(self, point: Plan) -> LngLat:
        """Bend the plan and put it on the globe."""
        u, v = point
        a, b, c, d, e, f = self.phases
        x = u - WIDTH / 2 + 95 * math.sin(v / 1150 + a) + 38 * math.sin(u / 620 + v / 900 + b)
        y = v - HEIGHT / 2 + 85 * math.sin(u / 1300 + c) + 34 * math.sin(v / 560 - u / 980 + d)
        x += 60 * math.sin(v / 2600 + e)
        y += 60 * math.sin(u / 2900 + f)
        cos, sin = math.cos(self.tilt), math.sin(self.tilt)
        return (
            self.town.lng + (x * cos - y * sin) / (METRES_PER_DEGREE * self.scale),
            self.town.lat + (x * sin + y * cos) / METRES_PER_DEGREE,
        )

    def metres(self, start: LngLat, end: LngLat) -> float:
        return math.hypot(
            (end[0] - start[0]) * METRES_PER_DEGREE * self.scale,
            (end[1] - start[1]) * METRES_PER_DEGREE,
        )

    # Plan

    def _river(self, u: float) -> float:
        return 2830 + 150 * math.sin(u / 760 + self.phases[0]) + 40 * math.sin(u / 290)

    def _shore(self, v: float) -> float:
        return -150 + 45 * math.sin(v / 520 + self.phases[1])

    def _is_wet(self, point: Plan) -> bool:
        return not self.town.coastal and abs(point[1] - self._river(point[0])) < 95

    def _landscape(self) -> None:
        far = COUNTRYSIDE
        if self.town.coastal:
            shore = [(self._shore(v), v) for v in _span(-far, HEIGHT + far, 130)]
            self.areas.append(("sand", [*shore, *((u + 75, v) for u, v in reversed(shore))]))
            self.areas.append(("water", [*shore, (-15_000, HEIGHT + far), (-15_000, -far)]))
        else:
            steps = _span(-far, WIDTH + far, 180)
            for kind, half in (("park", 88), ("water", 42)):
                north = [(u, self._river(u) + half) for u in steps]
                south = [(u, self._river(u) - half) for u in reversed(steps)]
                self.areas.append((kind, [*north, *south]))

    def _streets(self) -> None:
        rng = self.rng
        avenues = list(AVENUES)
        rng.shuffle(avenues)
        crossings: dict[tuple[str, int], set[float]] = defaultdict(set)
        locals_: list[tuple[str, list[Plan]]] = []
        names = self._names()

        blocks = [(col, row) for row in range(6) for col in range(6)]
        edge_blocks = [b for b in blocks if b[0] in (0, 5) or b[1] in (0, 5)]
        green = set(rng.sample([b for b in edge_blocks if 0 not in b], 2))
        works = set(rng.sample([b for b in edge_blocks if b not in green], 2))
        for col, row in blocks:
            west, east = COLUMNS[col], COLUMNS[col + 1]
            south, north = ROWS[row], ROWS[row + 1]
            if (col, row) in green:
                self.areas.append(("park", self._box(west, south, east, north, 14)))
                continue
            if (col, row) in works:
                self.areas.append(("works", self._box(west, south, east, north, 14)))
                across, up = 2, 2
            elif (col, row) == CENTER_BLOCK:
                across, up = 8, 6
            else:
                # Regular blocks, or long ones with narrow lanes between them.
                across, up = rng.choice(((7, 6), (6, 6), (4, 10), (10, 4), (5, 7), (8, 5)))
            us, vs = _span(west, east, across), _span(south, north, up)
            for index in range(1, across):
                locals_.append((next(names), [(us[index], v) for v in vs]))
                crossings["h", row].add(us[index])
                crossings["h", row + 1].add(us[index])
            for index in range(1, up):
                locals_.append((next(names), [(u, vs[index]) for u in us]))
                crossings["v", col].add(vs[index])
                crossings["v", col + 1].add(vs[index])
            if (col, row) == CENTER_BLOCK:
                self.areas.append(("park", self._box(us[3], vs[2], us[5], vs[4], 9)))
            elif rng.random() < 0.6 and (col, row) not in works:
                i, j = rng.randrange(across), rng.randrange(up)
                self.areas.append(("park", self._box(us[i], vs[j], us[i + 1], vs[j + 1], 8)))

        for name, points in locals_:
            for piece in self._dry_pieces(points):
                self.lines.append(("street", name, piece))
        for index, u in enumerate(COLUMNS):
            stops = sorted({*ROWS, *crossings["v", index]})
            self.lines.append(("avenue", avenues.pop(), [(u, v) for v in stops]))
        for index, v in enumerate(ROWS):
            stops = sorted({*COLUMNS, *crossings["h", index]})
            self.lines.append(("avenue", avenues.pop(), [(u, v) for u in stops]))

        far = COUNTRYSIDE
        roads: tuple[list[Plan], ...] = (
            [(COLUMNS[3], HEIGHT + step) for step in _span(0, far, 40)],
            [(COLUMNS[2], -step) for step in _span(0, far, 40)],
            [(WIDTH + step, ROWS[4]) for step in _span(0, far, 40)],
        )
        for road in roads:
            self.lines.append(("road", "", road))
        # Runs between two avenues. Trains are not part of the demo.
        self.lines.append(("rail", "", [(WIDTH + 260, v) for v in _span(-far, HEIGHT + far, 150)]))

    def _names(self) -> Any:
        words = [
            f"{kind} {word}{suffix}"
            for suffix in ("", " Dos", " Tres", " Cuatro", " Cinco", " Seis")
            for kind, word in zip(
                self.rng.choices(("Calle", "Calle", "Pasaje"), k=len(STREET_WORDS)),
                self.rng.sample(STREET_WORDS, len(STREET_WORDS)),
                strict=True,
            )
        ]
        self.rng.shuffle(words)
        return iter(words)

    def _box(
        self, west: float, south: float, east: float, north: float, inset: float
    ) -> list[Plan]:
        west, south, east, north = west + inset, south + inset, east - inset, north - inset
        return [
            *((u, south) for u in _span(west, east, 8)),
            *((east, v) for v in _span(south, north, 8)),
            *((u, north) for u in _span(east, west, 8)),
            *((west, v) for v in _span(north, south, 8)),
        ]

    def _dry_pieces(self, points: list[Plan]) -> list[list[Plan]]:
        """Local streets stop at the river. Only avenues have bridges."""
        pieces: list[list[Plan]] = [[]]
        for start, end in pairwise(points):
            if any(
                self._is_wet((x, y))
                for x, y in zip(_span(start[0], end[0], 6), _span(start[1], end[1], 6), strict=True)
            ):
                pieces.append([])
                continue
            if not pieces[-1]:
                pieces[-1].append(start)
            pieces[-1].append(end)
        return [piece for piece in pieces if piece]

    # Network

    def _network(self) -> None:
        index: dict[Plan, int] = {}
        found: list[tuple[int, int, str, int]] = []
        for kind, name, points in self.lines:
            if kind not in ("street", "avenue"):
                continue
            number = 100
            for start, end in pairwise(points):
                pair = []
                for point in (start, end):
                    key = (round(point[0], 2), round(point[1], 2))
                    if key not in index:
                        index[key] = len(self.nodes)
                        self.nodes.append(self.place(point))
                    pair.append(index[key])
                found.append((pair[0], pair[1], name, number))
                number += 100

        # Avenues form one connected frame: whatever it does not reach is a stray piece.
        near: dict[int, list[int]] = defaultdict(list)
        for tail, head, *_ in found:
            near[tail].append(head)
            near[head].append(tail)
        origin = index[(COLUMNS[2], ROWS[2])]
        reached, pending = {origin}, [origin]
        while pending:
            for other in near[pending.pop()]:
                if other not in reached:
                    reached.add(other)
                    pending.append(other)
        for tail, head, name, number in found:
            if tail not in reached:
                continue
            self.links[tail].append(len(self.edges))
            self.links[head].append(len(self.edges))
            length = self.metres(self.nodes[tail], self.nodes[head])
            self.edges.append(Edge(tail, head, name, length, number))
        self.lines = [
            line
            for line in self.lines
            if line[0] != "street"
            or index[(round(line[2][0][0], 2), round(line[2][0][1], 2))] in reached
        ]

    def _demand(self, edge: Edge) -> float:
        """Incidents gather around a few recurring spots, as they do in real towns."""
        middle = self._along(edge, 0.5)
        near = sum(
            weight * math.exp(-((self.metres(middle, spot) / 420) ** 2) / 2)
            for weight, spot in zip((5, 4, 3, 2, 2), self.hotspots, strict=True)
        )
        return edge.metres * (0.22 + near)

    def _along(self, edge: Edge, ratio: float) -> LngLat:
        (x1, y1), (x2, y2) = self.nodes[edge.start], self.nodes[edge.end]
        return x1 + (x2 - x1) * ratio, y1 + (y2 - y1) * ratio

    def spot(self, rng: random.Random) -> Spot:
        """A place on a street, with the address that matches it."""
        edge = rng.choices(self.edges, weights=self.weights)[0]
        ratio = rng.uniform(0.08, 0.92)
        return Spot(self._along(edge, ratio), f"{edge.street} {edge.number + int(ratio * 100)}")

    # Routes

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

    # Output

    def sectors(self) -> list[list[LngLat]]:
        """Six neighbours, north first, whose borders follow the avenues."""
        polygons = []
        for row in (3, 0):
            for col in (0, 2, 4):
                west, east = COLUMNS[col], COLUMNS[col + 2]
                south, north = ROWS[row], ROWS[row + 3]
                us, vs = _span(west, east, 12), _span(south, north, 12)
                ring = [
                    *((u, south) for u in us[:-1]),
                    *((east, v) for v in vs[:-1]),
                    *((u, north) for u in us[:0:-1]),
                    *((west, v) for v in vs[:0:-1]),
                ]
                polygons.append([self.place(point) for point in [*ring, ring[0]]])
        return polygons

    def features(self) -> list[dict[str, Any]]:
        def feature(kind: str, name: str, geometry: str, coordinates: Any) -> dict[str, Any]:
            return {
                "type": "Feature",
                "id": str(len(result)),
                "geometry": {"type": geometry, "coordinates": coordinates},
                "properties": {"kind": kind, "name": name},
            }

        def rounded(points: list[Plan]) -> list[list[float]]:
            return [[round(value, 6) for value in self.place(point)] for point in points]

        result: list[dict[str, Any]] = []
        town = self._box(-60, -60, WIDTH + 60, HEIGHT + 60, 0)
        for kind, ring in [("town", town), *self.areas]:
            result.append(feature(kind, "", "Polygon", [rounded([*ring, ring[0]])]))
        for kind, name, points in self.lines:
            result.append(feature(kind, name, "LineString", rounded(points)))
        return result


@lru_cache
def city(slug: str) -> City:
    return City(next(town for town in TOWNS if town.slug == slug))
