"""Draws the sign-in picture of the demo from its street data: python -m devtools.draw_streets.

The page uses it as a mask, so the file has shapes but no colours.
© OpenStreetMap contributors, like the data it comes from.
"""

from collections import defaultdict
from pathlib import Path

from app.demo.city import city

TARGET = Path(__file__).parents[2] / "frontend" / "public" / "streets.svg"
WIDTH = 2000


def _chains(edges: list[tuple[int, int]]) -> list[list[int]]:
    """Joins the pieces of a street, which makes the file several times smaller."""
    links: dict[int, list[int]] = defaultdict(list)
    for start, end in edges:
        links[start].append(end)
        links[end].append(start)
    chains = []
    # Starting at the tips avoids cutting a street in two.
    for first in sorted(links, key=lambda node: len(links[node]) != 1):
        while links[first]:
            chain = [first]
            while links[chain[-1]]:
                following = links[chain[-1]].pop()
                links[following].remove(chain[-1])
                chain.append(following)
            chains.append(chain)
    return chains


def main() -> None:
    town = city("santiago-centro")
    west, east = min(x for x, _ in town.nodes), max(x for x, _ in town.nodes)
    south, north = min(y for _, y in town.nodes), max(y for _, y in town.nodes)
    scale = WIDTH / (east - west)
    points = [
        (round((x - west) * scale), round((north - y) * scale / town.scale)) for x, y in town.nodes
    ]
    height = round((north - south) * scale / town.scale)
    streets: dict[str, list[tuple[int, int]]] = defaultdict(list)
    for edge in town.edges:
        streets[edge.name].append((edge.start, edge.end))
    paths = {"avenues": "", "streets": ""}
    for name, edges in sorted(streets.items()):
        kind = "avenues" if name.startswith("Av. ") else "streets"
        for chain in _chains(edges):
            paths[kind] += "M" + " ".join(f"{points[node][0]},{points[node][1]}" for node in chain)
    TARGET.write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" fill="none" '
        'stroke="#000" stroke-linecap="round" stroke-linejoin="round">'
        f'<path stroke-width="3" stroke-opacity=".55" d="{paths["streets"]}"/>'
        f'<path stroke-width="8" d="{paths["avenues"]}"/></svg>\n',
        encoding="utf-8",
        newline="\n",
    )


if __name__ == "__main__":
    main()
