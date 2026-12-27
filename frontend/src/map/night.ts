import type { Map as MapLibre } from 'maplibre-gl'

const STREET = '#2d3d47'
const AVENUE = '#445965'
const CASING = '#0f181d'
const RAIL = '#51636d'

/** OpenFreeMap's dark style is almost black. These colours match the interface. */
const PAINT: Record<string, Record<string, string>> = {
  background: { 'background-color': '#172228' },
  water: { 'fill-color': '#0f3a4d' },
  waterway: { 'line-color': '#0f3a4d' },
  landuse_residential: { 'fill-color': '#172228' },
  landcover_wood: { 'fill-color': '#1b3a30' },
  landuse_park: { 'fill-color': '#1b3a30' },
  building: { 'fill-color': '#1e2b32', 'fill-outline-color': '#273740' },
  road_area_pier: { 'fill-color': '#172228' },
  road_pier: { 'line-color': '#172228' },
  highway_path: { 'line-color': STREET },
  highway_minor: { 'line-color': STREET },
  highway_major_casing: { 'line-color': CASING },
  highway_major_inner: { 'line-color': AVENUE },
  highway_major_subtle: { 'line-color': AVENUE },
  highway_motorway_casing: { 'line-color': CASING },
  highway_motorway_inner: { 'line-color': '#5b7381' },
  highway_motorway_subtle: { 'line-color': AVENUE },
  railway: { 'line-color': RAIL },
  railway_minor: { 'line-color': RAIL },
  railway_transit: { 'line-color': RAIL },
  highway_name_other: { 'text-color': '#a3b4bd', 'text-halo-color': '#172228' },
  highway_name_motorway: { 'text-color': '#a3b4bd' },
}

export function paintNight(map: MapLibre) {
  // The original leaves out lawns, which are most of the city's parks.
  if (map.getSource('openmaptiles') && map.getLayer('waterway'))
    map.addLayer(
      {
        id: 'lawns',
        type: 'fill',
        source: 'openmaptiles',
        'source-layer': 'landcover',
        filter: ['==', ['get', 'class'], 'grass'],
        paint: { 'fill-color': '#1b3a30' },
      },
      'waterway',
    )
  for (const [layer, paint] of Object.entries(PAINT))
    if (map.getLayer(layer))
      for (const [property, color] of Object.entries(paint))
        map.setPaintProperty(layer, property as 'fill-color', color)
}
