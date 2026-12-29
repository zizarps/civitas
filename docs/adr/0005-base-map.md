# ADR 0005: OpenFreeMap as the default base map

Status: accepted, amended in 0.3.0

## Context
The map is the core of the operations center. A public repository cannot ship API keys, and anyone must be able to clone and run it.

## Decision
Vector tiles from OpenFreeMap (OpenStreetMap data, OpenMapTiles schema), with attribution always visible. Both style URLs are build-time settings (`VITE_MAP_STYLE_LIGHT`, `VITE_MAP_STYLE_DARK`), so a municipality can point to its own tile server. If the base map fails to load, sectors, incidents and units still render over a plain background.

Address search queries the platform's own data (incidents, points of interest, sectors). A public geocoder is not wired in: it would send incident addresses to a third party.

## Amendment: real streets in the demo
Version 0.2.0 drew invented towns, so that no fictional incident could appear at a real address. The result looked artificial and hid the part of the product people judge first: the map.

From 0.3.0 the demo uses the same tile map as everyone else, over Santiago Centro and Providencia. These limits keep the reason for the earlier choice:

- Incidents sit at street crossings and never carry a house number.
- Organizations are named after the area and marked as fictional data. Neighborhood councils, schools and clinics have invented names.
- Street networks are stored in the repository (`backend/app/demo/streets`), so units follow real streets without calling a routing service. `python -m devtools.extract_streets` rebuilds them, and `python -m devtools.draw_streets` draws the sign-in page from them. They keep the ODbL license of OpenStreetMap.

The cost is that the demo map needs an internet connection. Without one, the plain background applies as it does everywhere else. One-way streets are not modelled.
