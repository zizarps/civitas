# ADR 0005: OpenFreeMap as the default base map

Status: accepted

## Context
The map is the core of the operations center. A public repository cannot ship API keys, and anyone must be able to clone and run it.

## Decision
Vector tiles from OpenFreeMap (OpenStreetMap data, OpenMapTiles schema), with attribution always visible. Both style URLs are build-time settings (`VITE_MAP_STYLE_LIGHT`, `VITE_MAP_STYLE_DARK`), so a municipality can point to its own tile server. If the base map fails to load, sectors, incidents and units still render over a plain background.

Address search queries the platform's own data (incidents, points of interest, sectors). A public geocoder is not wired in: it would send incident addresses to a third party.
