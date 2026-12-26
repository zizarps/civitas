# ADR 0005: OpenFreeMap as the default base map

Status: accepted, amended in 0.2.0

## Context
The map is the core of the operations center. A public repository cannot ship API keys, and anyone must be able to clone and run it.

## Decision
Vector tiles from OpenFreeMap (OpenStreetMap data, OpenMapTiles schema), with attribution always visible. Both style URLs are build-time settings (`VITE_MAP_STYLE_LIGHT`, `VITE_MAP_STYLE_DARK`), so a municipality can point to its own tile server. If the base map fails to load, sectors, incidents and units still render over a plain background.

Address search queries the platform's own data (incidents, points of interest, sectors). A public geocoder is not wired in: it would send incident addresses to a third party.

## Amendment: invented towns in the demo
The demo first placed fictional incidents on real streets with their names hidden. Anyone who knew the city could still recognize it, and fictional incidents would appear to happen at real addresses.

Demo organizations now get a town generated from their name (`backend/app/demo/city.py`): streets, a river or a coast, parks and addresses. The result is always the same for the same name, so every process agrees without storing it. The towns sit in the open Pacific, where no real street can match. Real organizations keep the tile map.

The cost is a street generator to maintain, about as large as a module. In return the demo works offline and simulated units follow streets.
