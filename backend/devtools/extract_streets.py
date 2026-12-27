"""Builds app/demo/streets/*.json from OpenStreetMap: python -m devtools.extract_streets FILE.

FILE is the JSON answer of the Overpass API to QUERY. Run it again only to refresh the data.
The result is a derived database under the ODbL (© OpenStreetMap contributors).
"""

import heapq
import json
import math
import sys
from collections import defaultdict
from itertools import combinations, pairwise
from pathlib import Path
from typing import Any

QUERY = """
[out:json][timeout:90];
way["highway"~"^(primary|secondary|tertiary|residential|unclassified|living_street)(_link)?$"]
  (-33.476,-70.690,-33.415,-70.585);
out body geom;
"""
TARGET = Path(__file__).parents[1] / "app" / "demo" / "streets"
METRES_PER_DEGREE = 111_320.0
SCALE = math.cos(math.radians(33.45))
MARGIN = 60  # Streets this close to a sector are kept, so that its avenues are whole.
STRAIGHT = 2.0  # Bends smaller than this, in metres, are dropped.

type LngLat = tuple[float, float]

# Each border runs along the named street. An empty name is a straight line.
CORNERS: dict[str, LngLat] = {
    "matucana-balmaceda": (-70.6793, -33.4274),
    "norte sur-balmaceda": (-70.6606, -33.4317),
    "san antonio-forestal": (-70.6490, -33.4338),
    "baquedano": (-70.6352, -33.4372),
    "matucana-alameda": (-70.6790, -33.4507),
    "norte sur-alameda": (-70.6607, -33.4465),
    "san antonio-alameda": (-70.6484, -33.4436),
    "exposicion-blanco": (-70.6783, -33.4582),
    "norte sur-blanco": (-70.6577, -33.4565),
    "viel-matta": (-70.6565, -33.4603),
    "vicuna-matta": (-70.6298, -33.4555),
    "viel-nuble": (-70.6560, -33.4700),
    "san diego-placer": (-70.6483, -33.4757),
    "santa rosa-placer": (-70.6420, -33.4753),
    "santa rosa-nuble": (-70.6423, -33.4691),
    "vicuna-nuble": (-70.6264, -33.4674),
    "vicuna-rancagua": (-70.6338, -33.4418),
    "seminario-bilbao": (-70.6296, -33.4425),
    "salvador-providencia": (-70.6265, -33.4337),
    "salvador-bilbao": (-70.6242, -33.4412),
    "montt-providencia": (-70.6198, -33.4296),
    "montt-eliodoro": (-70.6174, -33.4333),
    "montt-bilbao": (-70.6155, -33.4395),
    "valdivia-providencia": (-70.6120, -33.4246),
    "valdivia-eliodoro": (-70.6100, -33.4314),
    "valdivia-bilbao": (-70.6079, -33.4384),
    "tobalaba-providencia": (-70.6015, -33.4182),
    "tobalaba-eliodoro": (-70.5911, -33.4263),
    "tobalaba-bilbao": (-70.5848, -33.4318),
}
ALAMEDA, NORTH_SOUTH = "Bernardo O'Higgins", "Manuel Rodríguez"
SECTORS: dict[str, dict[str, tuple[tuple[str, str], ...]]] = {
    "santiago-centro": {
        "Yungay": (
            ("matucana-balmaceda", "Balmaceda"),
            ("norte sur-balmaceda", NORTH_SOUTH),
            ("norte sur-alameda", ALAMEDA),
            ("matucana-alameda", "Matucana"),
        ),
        "Centro Histórico": (
            ("norte sur-balmaceda", ""),
            ("san antonio-forestal", "San Antonio"),
            ("san antonio-alameda", ALAMEDA),
            ("norte sur-alameda", NORTH_SOUTH),
        ),
        "Bellas Artes": (
            ("san antonio-forestal", "Ismael Valdés Vergara"),
            ("baquedano", ALAMEDA),
            ("san antonio-alameda", "San Antonio"),
        ),
        "República": (
            ("matucana-alameda", ALAMEDA),
            ("norte sur-alameda", NORTH_SOUTH),
            ("norte sur-blanco", "Blanco Encalada"),
            ("exposicion-blanco", "Exposición"),
        ),
        "San Diego": (
            ("norte sur-alameda", ALAMEDA),
            ("baquedano", "Vicuña Mackenna"),
            ("vicuna-matta", "Matta"),
            ("viel-matta", "Viel"),
            ("norte sur-blanco", NORTH_SOUTH),
        ),
        "Franklin": (
            ("viel-matta", "Matta"),
            ("vicuna-matta", "Vicuña Mackenna"),
            ("vicuna-nuble", "Ñuble"),
            ("santa rosa-nuble", "Santa Rosa"),
            ("santa rosa-placer", "Placer"),
            ("san diego-placer", ""),
            ("viel-nuble", "Viel"),
        ),
    },
    "providencia": {
        "Parque Bustamante": (
            ("baquedano", "Providencia"),
            ("salvador-providencia", "Salvador"),
            ("salvador-bilbao", "Bilbao"),
            ("seminario-bilbao", ""),
            ("vicuna-rancagua", "Vicuña Mackenna"),
        ),
        "Manuel Montt": (
            ("salvador-providencia", "Providencia"),
            ("montt-providencia", "Manuel Montt"),
            ("montt-eliodoro", "Manuel Montt"),
            ("montt-bilbao", "Bilbao"),
            ("salvador-bilbao", "Salvador"),
        ),
        "Pedro de Valdivia": (
            ("montt-providencia", "Providencia"),
            ("valdivia-providencia", "Pedro de Valdivia"),
            ("valdivia-eliodoro", "Eliodoro Yáñez"),
            ("montt-eliodoro", "Manuel Montt"),
        ),
        "Inés de Suárez": (
            ("montt-eliodoro", "Eliodoro Yáñez"),
            ("valdivia-eliodoro", "Pedro de Valdivia"),
            ("valdivia-bilbao", "Bilbao"),
            ("montt-bilbao", "Manuel Montt"),
        ),
        "Los Leones": (
            ("valdivia-providencia", "Providencia"),
            ("tobalaba-providencia", "Tobalaba"),
            ("tobalaba-eliodoro", "Eliodoro Yáñez"),
            ("valdivia-eliodoro", "Pedro de Valdivia"),
        ),
        "Diego de Almagro": (
            ("valdivia-eliodoro", "Eliodoro Yáñez"),
            ("tobalaba-eliodoro", "Tobalaba"),
            ("tobalaba-bilbao", "Bilbao"),
            ("valdivia-bilbao", "Pedro de Valdivia"),
        ),
    },
}


def metres(start: LngLat, end: LngLat) -> float:
    return METRES_PER_DEGREE * math.hypot((end[0] - start[0]) * SCALE, end[1] - start[1])


def offset(point: LngLat, start: LngLat, end: LngLat) -> float:
    """Distance from a point to a segment, in metres."""
    ax, ay = (end[0] - start[0]) * SCALE, end[1] - start[1]
    px, py = (point[0] - start[0]) * SCALE, point[1] - start[1]
    length = ax * ax + ay * ay
    ratio = max(0.0, min(1.0, (px * ax + py * ay) / length)) if length else 0.0
    return METRES_PER_DEGREE * math.hypot(px - ax * ratio, py - ay * ratio)


def simplify(line: list[LngLat], tolerance: float) -> list[LngLat]:
    """Douglas-Peucker."""
    if len(line) < 3:
        return line
    far = max(range(1, len(line) - 1), key=lambda i: offset(line[i], line[0], line[-1]))
    if offset(line[far], line[0], line[-1]) <= tolerance:
        return [line[0], line[-1]]
    return simplify(line[: far + 1], tolerance)[:-1] + simplify(line[far:], tolerance)


def inside(point: LngLat, ring: list[LngLat]) -> bool:
    crossings = 0
    for (x1, y1), (x2, y2) in pairwise(ring):
        if (y1 > point[1]) != (y2 > point[1]):
            crossings += point[0] < x1 + (point[1] - y1) * (x2 - x1) / (y2 - y1)
    return crossings % 2 == 1


class Streets:
    def __init__(self, ways: list[dict[str, Any]]) -> None:
        self.ways = ways
        self.at: dict[int, LngLat] = {}
        for way in ways:
            for node, place in zip(way["nodes"], way["geometry"], strict=True):
                self.at[node] = (round(place["lon"], 6), round(place["lat"], 6))
        self.borders: dict[tuple[str, str], list[LngLat]] = {}

    def border(self, start: str, end: str, street: str) -> list[LngLat]:
        """Neighbours share their border, so each one is traced once."""
        if (end, start) in self.borders:
            return self.borders[end, start][::-1]
        origin, target = CORNERS[start], CORNERS[end]
        line = [origin, *(self._along(origin, target, street) if street else []), target]
        self.borders[start, end] = simplify(line, 4)
        return self.borders[start, end]

    def _along(self, origin: LngLat, target: LngLat, street: str) -> list[LngLat]:
        links: dict[int, set[int]] = defaultdict(set)
        for way in self.ways:
            if street in way["tags"].get("name", ""):
                for a, b in pairwise(way["nodes"]):
                    links[a].add(b)
                    links[b].add(a)
        # Joins the two carriageways of an avenue, which are separate lines.
        for a, b in combinations(tuple(links), 2):
            if metres(self.at[a], self.at[b]) < 45:
                links[a].add(b)
                links[b].add(a)
        first = min(links, key=lambda node: metres(self.at[node], origin))
        last = min(links, key=lambda node: metres(self.at[node], target))
        costs, previous, queue = {first: 0.0}, dict[int, int](), [(0.0, first)]
        while queue:
            cost, node = heapq.heappop(queue)
            if node == last:
                break
            for other in links[node]:
                total = cost + metres(self.at[node], self.at[other])
                if total < costs.get(other, math.inf):
                    costs[other], previous[other] = total, node
                    heapq.heappush(queue, (total, other))
        direct = metres(origin, target)
        if last not in costs or costs[last] > direct * 1.3:
            print(f"  {street}: not continuous, using a straight line")
            return []
        path = [last]
        while path[-1] in previous:
            path.append(previous[path[-1]])
        # The ends hang from the corners, which may sit on the other carriageway.
        return [self.at[node] for node in reversed(path)][1:-1]

    def town(self, borders: dict[str, tuple[tuple[str, str], ...]]) -> dict[str, Any]:
        sectors = {}
        for name, corners in borders.items():
            ring = [CORNERS[corners[0][0]]]
            for (start, street), (end, _) in pairwise((*corners, corners[0])):
                ring += self.border(start, end, street)[1:]
            sectors[name] = ring

        def near(point: LngLat) -> bool:
            return any(
                inside(point, ring) or any(offset(point, *side) < MARGIN for side in pairwise(ring))
                for ring in sectors.values()
            )

        kept = {node for node, point in self.at.items() if near(point)}
        uses: dict[int, int] = defaultdict(int)
        for way in self.ways:
            for node in way["nodes"]:
                uses[node] += 1
        pieces: list[tuple[str, list[int]]] = []
        for way in self.ways:
            name = way["tags"].get("name", "").replace("Avenida ", "Av. ")
            run: list[int] = []
            for node in [*way["nodes"], 0]:
                if node in kept:
                    run.append(node)
                if node not in kept or uses[node] > 1:
                    if len(run) > 1:
                        pieces.append((name, run))
                    run = [node] if node in kept else []

        nodes: dict[LngLat, int] = {}
        names: dict[str, int] = {}
        links: dict[int, set[int]] = defaultdict(set)
        edges: dict[tuple[int, int], int] = {}
        for name, run in pieces:
            for a, b in pairwise(simplify([self.at[node] for node in run], STRAIGHT)):
                pair = nodes.setdefault(a, len(nodes)), nodes.setdefault(b, len(nodes))
                if pair[0] == pair[1]:
                    continue
                edges[pair] = names.setdefault(name, len(names))
                links[pair[0]].add(pair[1])
                links[pair[1]].add(pair[0])

        # Whatever the main network does not reach would strand a unit.
        largest: set[int] = set()
        pending = set(links)
        while pending:
            group, queue = set[int](), [pending.pop()]
            while queue:
                node = queue.pop()
                group.add(node)
                queue += links[node] - group
            pending -= group
            largest = max(largest, group, key=len)
        order = {node: index for index, node in enumerate(sorted(largest))}
        points = list(nodes)
        return {
            "source": "© OpenStreetMap contributors, ODbL 1.0",
            "names": list(names),
            "nodes": [points[node] for node in order],
            "edges": [[order[a], order[b], name] for (a, b), name in edges.items() if a in order],
            "sectors": sectors,
        }


def main() -> None:
    streets = Streets(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))["elements"])
    TARGET.mkdir(exist_ok=True)
    for slug, borders in SECTORS.items():
        town = streets.town(borders)
        text = json.dumps(town, ensure_ascii=False, separators=(",", ":"))
        (TARGET / f"{slug}.json").write_text(text + "\n", encoding="utf-8", newline="\n")
        print(f"{slug}: {len(town['nodes'])} corners, {len(town['edges'])} stretches")


if __name__ == "__main__":
    main()
