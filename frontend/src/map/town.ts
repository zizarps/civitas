import type { StyleSpecification } from 'maplibre-gl'
import type { FeatureCollection } from '../api/types'
import type { Theme } from '../stores'

const COLORS = {
  light: {
    land: '#e2e8e4',
    town: '#e9eef0',
    park: '#cfe0d1',
    works: '#dcdfe4',
    sand: '#ece4d2',
    water: '#b5d0db',
    street: '#ffffff',
    avenue: '#ffffff',
    casing: '#c6d1d6',
    rail: '#9fadb4',
  },
  dark: {
    land: '#121d1e',
    town: '#141f25',
    park: '#183029',
    works: '#1b2229',
    sand: '#2a2b27',
    water: '#0f3242',
    street: '#2a3942',
    avenue: '#3b4d57',
    casing: '#0f181d',
    rail: '#51636d',
  },
} satisfies Record<Theme, Record<string, string>>

/** Background alone, for when there is no cartography to show. */
export const blankStyle = (theme: Theme): StyleSpecification => ({
  version: 8,
  sources: {},
  layers: [
    { id: 'background', type: 'background', paint: { 'background-color': COLORS[theme].town } },
  ],
})

/** Draws an invented town from its own streets, without asking any tile server. */
export function townStyle(town: FeatureCollection, theme: Theme): StyleSpecification {
  const color = COLORS[theme]
  const source = 'town'
  const width = (base: number): ['interpolate', ['exponential', number], ['zoom'], ...number[]] => [
    'interpolate',
    ['exponential', 1.6],
    ['zoom'],
    12,
    base * 0.28,
    14,
    base * 0.8,
    18,
    base * 7,
  ]
  const round = { 'line-cap': 'round', 'line-join': 'round' } as const
  return {
    version: 8,
    sources: {
      town: { type: 'geojson', data: town as unknown as GeoJSON.FeatureCollection },
    },
    layers: [
      { id: 'background', type: 'background', paint: { 'background-color': color.land } },
      {
        id: 'town-areas',
        type: 'fill',
        source,
        filter: ['==', ['geometry-type'], 'Polygon'],
        paint: {
          'fill-antialias': false,
          'fill-color': [
            'match',
            ['get', 'kind'],
            'town',
            color.town,
            'park',
            color.park,
            'works',
            color.works,
            'sand',
            color.sand,
            color.water,
          ],
        },
      },
      {
        id: 'town-rail',
        type: 'line',
        source,
        filter: ['==', ['get', 'kind'], 'rail'],
        paint: { 'line-color': color.rail, 'line-width': 1.5, 'line-dasharray': [5, 2] },
      },
      {
        id: 'town-streets',
        type: 'line',
        source,
        filter: ['==', ['get', 'kind'], 'street'],
        layout: round,
        paint: { 'line-color': color.street, 'line-width': width(2.6) },
      },
      {
        id: 'town-avenue-casing',
        type: 'line',
        source,
        filter: ['in', ['get', 'kind'], ['literal', ['avenue', 'road']]],
        layout: round,
        paint: { 'line-color': color.casing, 'line-width': width(6.6) },
      },
      {
        id: 'town-avenues',
        type: 'line',
        source,
        filter: ['in', ['get', 'kind'], ['literal', ['avenue', 'road']]],
        layout: round,
        paint: { 'line-color': color.avenue, 'line-width': width(4.8) },
      },
      ...(['avenue', 'street'] as const).map((kind) => ({
        id: `town-${kind}-names`,
        type: 'symbol' as const,
        source,
        minzoom: kind === 'avenue' ? 13.6 : 15.6,
        filter: ['==', ['get', 'kind'], kind] as ['==', ['get', string], string],
        layout: {
          'symbol-placement': 'line' as const,
          'symbol-spacing': 420,
          'icon-image': ['concat', 'civitas|street|', ['get', 'name']] as [
            'concat',
            string,
            ['get', string],
          ],
          'icon-keep-upright': true,
          // Collision boxes ignore the rotation along the street, so upright names need the height.
          'icon-padding': [40, 2, 40, 2] as [number, number, number, number],
        },
      })),
    ],
  }
}
