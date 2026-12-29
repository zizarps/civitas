import type { Map as MapLibre } from 'maplibre-gl'

/** Replaces each colour a layer of the original style paints with. */
type Paint = Record<string, string>

function repaint(map: MapLibre, layer: string, paint: Paint) {
  if (!map.getLayer(layer)) return
  for (const [property, color] of Object.entries(paint))
    map.setPaintProperty(layer, property as 'fill-color', color)
}

const STREET = '#2d3d47'
const AVENUE = '#445965'
const CASING = '#0f181d'
const RAIL = '#51636d'

/** OpenFreeMap's dark style is almost black. These colours match the interface. */
const NIGHT: Record<string, Paint> = {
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
  for (const [layer, paint] of Object.entries(NIGHT)) repaint(map, layer, paint)
  // Its pattern is missing from the style's images, which hides the layer.
  if (map.getLayer('landcover_wood'))
    map.setPaintProperty('landcover_wood', 'fill-pattern', undefined)
}

const CITY = '#eaeff1'
const GRASS = '#d2e2d3'
const DAY_CASING = '#bccad0'
const DAY_NAMES = { 'text-color': '#4a5b64', 'text-halo-color': '#f6f9fa' }

/** First match wins. Layers that match nothing keep their original look. */
const DAY: [RegExp, Paint][] = [
  [/^background$/, { 'background-color': CITY }],
  [/^landuse_residential$/, { 'fill-color': CITY }],
  [/^landuse_(school|hospital)$/, { 'fill-color': '#e2e9eb' }],
  [/^(park|landcover_(wood|grass)|landuse_(pitch|track|cemetery))$/, { 'fill-color': GRASS }],
  [/^park_outline$/, { 'line-color': GRASS }],
  [/^water$/, { 'fill-color': '#aecfda' }],
  [/^waterway_(river|other|tunnel)$/, { 'line-color': '#aecfda' }],
  [/^building$/, { 'fill-color': '#dde5e8', 'fill-outline-color': '#d0dadf' }],
  [/_rail(_hatching)?$/, { 'line-color': '#aebcc3' }],
  [/_casing$/, { 'line-color': DAY_CASING }],
  [/^(road|bridge|tunnel)_motorway/, { 'line-color': '#d3dfe4' }],
  [/^(road|bridge|tunnel)_(link|secondary|trunk)/, { 'line-color': '#ffffff' }],
  [/^highway-name/, DAY_NAMES],
]
/** Shields, shops, arrows and the name of the city compete with the incidents. */
const DAY_HIDDEN =
  /^(building-3d|label_city|poi_|highway-shield|road_shield|road_one_way|road_area_pattern)/

/** OpenFreeMap's light style paints avenues yellow, which here means medium priority. */
export function paintDay(map: MapLibre) {
  for (const id of map.getLayersOrder()) {
    if (DAY_HIDDEN.test(id)) map.setLayoutProperty(id, 'visibility', 'none')
    const match = DAY.find(([pattern]) => pattern.test(id))
    if (match) repaint(map, id, match[1])
  }
}
