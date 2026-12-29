import {
  Map as MapLibre,
  NavigationControl,
  Popup,
  ScaleControl,
  setWorkerUrl,
  type ExpressionSpecification,
  type GeoJSONSource,
  type MapMouseEvent,
  type MapTouchEvent,
  type StyleSpecification,
} from 'maplibre-gl'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'
import { useEffect, useEffectEvent, useRef, useState } from 'react'
import type { FeatureCollection, Resource } from '../api/types'
import { boundsOf, draftToGeoJson, middle, type Bounds, type Draft, type LngLat } from '../lib/geo'
import { usePreferences, type Theme } from '../stores'
import { installImages } from './images'
import { paintDay, paintNight } from './base-map'

setWorkerUrl(workerUrl)

const STYLES: Record<Theme, string> = {
  light: import.meta.env.VITE_MAP_STYLE_LIGHT || 'https://tiles.openfreemap.org/styles/liberty',
  dark: import.meta.env.VITE_MAP_STYLE_DARK || 'https://tiles.openfreemap.org/styles/dark',
}
const EMPTY: GeoJSON.FeatureCollection = { type: 'FeatureCollection', features: [] }

const blankStyle = (theme: Theme): StyleSpecification => ({
  version: 8,
  sources: {},
  layers: [
    {
      id: 'background',
      type: 'background',
      paint: { 'background-color': theme === 'dark' ? '#131d23' : '#e4eaec' },
    },
  ],
})

export interface MapData {
  incidents?: FeatureCollection
  sectors?: FeatureCollection
  places?: FeatureCollection
  density?: FeatureCollection
  units?: Resource[]
}

/** What the map shows: enough to open it again in the same place. */
export interface MapFrame {
  center: LngLat
  zoom: number
}

interface Props extends MapData {
  center: LngLat
  zoom: number
  /** Area to show whole when the map opens. Moving the map afterwards is up to the person. */
  bounds?: Bounds | null
  label: string
  selectedId?: string | null
  onSelectIncident?: (id: string) => void
  onSelectUnit?: (id: string) => void
  /** When set, clicks report a position instead of selecting. */
  onPick?: (position: LngLat) => void
  picked?: LngLat | null
  measure?: LngLat[]
  /** The outline of a sector, whose corners can be added, dragged and removed. */
  draft?: Draft | null
  onDraft?: (draft: Draft) => void
  focus?: { position: LngLat; at: number } | null
  /** Called when the person has moved the map. */
  onFrame?: (frame: MapFrame) => void
}

const asGeoJson = (data?: FeatureCollection) =>
  (data as unknown as GeoJSON.FeatureCollection | undefined) ?? EMPTY

function unitsToGeoJson(units: Resource[] = []): GeoJSON.FeatureCollection {
  return {
    type: 'FeatureCollection',
    features: units
      .filter((unit) => unit.lng !== null && unit.lat !== null)
      .filter((unit) => !['maintenance', 'out_of_service'].includes(unit.status))
      .map((unit) => ({
        type: 'Feature',
        geometry: { type: 'Point', coordinates: [unit.lng as number, unit.lat as number] },
        properties: { id: unit.id, code: unit.code, status: unit.status },
      })),
  }
}

function measureToGeoJson(
  points: LngLat[] = [],
  picked?: LngLat | null,
): GeoJSON.FeatureCollection {
  const features: GeoJSON.Feature[] = [...points, ...(picked ? [picked] : [])].map((position) => ({
    type: 'Feature',
    geometry: { type: 'Point', coordinates: position },
    properties: {},
  }))
  if (points.length > 1)
    features.push({
      type: 'Feature',
      geometry: { type: 'LineString', coordinates: points },
      properties: {},
    })
  return { type: 'FeatureCollection', features }
}

/** One point per sector: labelling the polygon would repeat its name in every tile. */
function centersOf(sectors?: FeatureCollection): GeoJSON.FeatureCollection {
  return {
    type: 'FeatureCollection',
    features: (sectors?.features ?? []).flatMap((feature) => {
      const bounds = boundsOf([feature])
      if (!bounds) return []
      const [west, south, east, north] = bounds
      return {
        type: 'Feature',
        properties: feature.properties,
        geometry: { type: 'Point', coordinates: [(west + east) / 2, (south + north) / 2] },
      }
    }),
  }
}

const css = (name: string) =>
  getComputedStyle(document.documentElement).getPropertyValue(name).trim()

const incidentIcon = (selected: string | null | undefined): ExpressionSpecification => [
  'concat',
  'civitas|incident|',
  ['get', 'priority'],
  ['case', ['==', ['get', 'id'], selected ?? ''], '|selected', '|'],
]

/** Index of the point under the pointer, with some margin for fingers. */
function pointAt(map: MapLibre, points: LngLat[], { x, y }: { x: number; y: number }) {
  const reach = matchMedia('(pointer: coarse)').matches ? 20 : 9
  return points.findLastIndex((point) => {
    const screen = map.project(point)
    return Math.hypot(screen.x - x, screen.y - y) <= reach
  })
}

function addLayers(map: MapLibre) {
  const empty = { type: 'geojson' as const, data: EMPTY }
  map.addSource('sectors', empty)
  map.addSource('sector-centers', empty)
  map.addSource('density', empty)
  map.addSource('places', empty)
  map.addSource('units', empty)
  map.addSource('drawing', empty)
  map.addSource('draft', empty)
  map.addSource('incidents', {
    ...empty,
    cluster: true,
    clusterRadius: 38,
    clusterMaxZoom: 15,
    clusterProperties: {
      rank: ['min', ['match', ['get', 'priority'], 'critical', 0, 'high', 1, 'medium', 2, 3]],
    },
  })
  const accent = css('--accent')
  map.addLayer({
    id: 'density',
    type: 'fill',
    source: 'density',
    paint: {
      'fill-color': css('--series-1'),
      'fill-opacity': ['interpolate', ['linear'], ['get', 'total'], 3, 0.15, 15, 0.45, 50, 0.8],
      'fill-outline-color': css('--panel'),
    },
  })
  map.addLayer({
    id: 'sectors',
    type: 'line',
    source: 'sectors',
    paint: {
      'line-color': accent,
      'line-width': 1.5,
      'line-dasharray': [4, 2],
      'line-opacity': 0.8,
    },
  })
  map.addLayer({
    id: 'sector-names',
    type: 'symbol',
    source: 'sector-centers',
    layout: { 'icon-image': ['concat', 'civitas|label|', ['get', 'name'], '|strong'] },
  })
  map.addLayer({
    id: 'places',
    type: 'circle',
    source: 'places',
    paint: {
      'circle-radius': 4,
      'circle-color': css('--panel'),
      'circle-stroke-width': 2,
      'circle-stroke-color': css('--muted'),
    },
  })
  map.addLayer({
    id: 'place-names',
    type: 'symbol',
    source: 'places',
    layout: {
      'icon-image': ['concat', 'civitas|label|', ['get', 'name'], '|'],
      'icon-offset': [0, 13],
    },
  })
  map.addLayer({
    id: 'clusters',
    type: 'symbol',
    source: 'incidents',
    filter: ['has', 'point_count'],
    layout: {
      'icon-image': ['concat', 'civitas|cluster|', ['get', 'point_count'], '|', ['get', 'rank']],
      'icon-allow-overlap': true,
      'icon-ignore-placement': true,
    },
  })
  map.addLayer({
    id: 'incidents',
    type: 'symbol',
    source: 'incidents',
    filter: ['!', ['has', 'point_count']],
    layout: {
      'icon-image': incidentIcon(null),
      'icon-allow-overlap': true,
      'icon-ignore-placement': true,
    },
  })
  map.addLayer({
    id: 'units',
    type: 'symbol',
    source: 'units',
    layout: {
      'icon-image': ['concat', 'civitas|unit|', ['get', 'code'], '|', ['get', 'status']],
      // Above its position, so it does not hide the incident it attends.
      'icon-anchor': 'bottom',
      'icon-offset': [0, -8],
      'icon-allow-overlap': true,
      'icon-ignore-placement': true,
    },
  })
  map.addLayer({
    id: 'draft-area',
    type: 'fill',
    source: 'draft',
    filter: ['==', ['geometry-type'], 'Polygon'],
    paint: { 'fill-color': accent, 'fill-opacity': 0.18 },
  })
  map.addLayer({
    id: 'draft-line',
    type: 'line',
    source: 'draft',
    filter: ['==', ['geometry-type'], 'LineString'],
    paint: { 'line-color': accent, 'line-width': 2.5 },
  })
  map.addLayer({
    id: 'draft-points',
    type: 'circle',
    source: 'draft',
    filter: ['==', ['geometry-type'], 'Point'],
    paint: {
      'circle-radius': ['case', ['has', 'corner'], 5, 3],
      'circle-color': css('--panel'),
      'circle-stroke-width': ['case', ['has', 'corner'], 2.5, 1.5],
      'circle-stroke-color': accent,
    },
  })
  map.addLayer({
    id: 'drawing-line',
    type: 'line',
    source: 'drawing',
    filter: ['==', ['geometry-type'], 'LineString'],
    paint: { 'line-color': css('--series-2'), 'line-width': 2.5 },
  })
  map.addLayer({
    id: 'drawing-points',
    type: 'circle',
    source: 'drawing',
    filter: ['==', ['geometry-type'], 'Point'],
    paint: {
      'circle-radius': 6,
      'circle-color': css('--series-2'),
      'circle-stroke-width': 2,
      'circle-stroke-color': css('--panel'),
    },
  })
}

export function MapView(props: Props) {
  const container = useRef<HTMLDivElement>(null)
  const mapRef = useRef<MapLibre | null>(null)
  const [ready, setReady] = useState(0)
  const [baseFailed, setBaseFailed] = useState(false)
  const theme = usePreferences((state) => state.theme)
  const {
    incidents,
    sectors,
    places,
    density,
    units,
    picked,
    measure,
    draft,
    selectedId,
    focus,
    bounds,
  } = props
  const setData = (source: string, data: GeoJSON.FeatureCollection) =>
    void mapRef.current?.getSource<GeoJSONSource>(source)?.setData(data)

  const click = useEffectEvent((map: MapLibre, event: MapMouseEvent) => {
    if (props.onPick) {
      props.onPick([event.lngLat.lng, event.lngLat.lat])
      return
    }
    if (props.draft) {
      const { ring, closed } = props.draft
      if (closed) return
      const corner = pointAt(map, ring, event.point)
      if (corner === -1)
        props.onDraft?.({ ring: [...ring, [event.lngLat.lng, event.lngLat.lat]], closed })
      else if (corner === 0 && ring.length > 2) props.onDraft?.({ ring, closed: true })
      return
    }
    const [feature] = map.queryRenderedFeatures(event.point, {
      layers: ['units', 'incidents', 'clusters'],
    })
    if (!feature) return
    const properties = feature.properties as { id: string; cluster_id?: number }
    if (feature.layer.id === 'units') props.onSelectUnit?.(properties.id)
    else if (feature.layer.id === 'incidents') props.onSelectIncident?.(properties.id)
    else if (properties.cluster_id !== undefined)
      void map
        .getSource<GeoJSONSource>('incidents')
        ?.getClusterExpansionZoom(properties.cluster_id)
        .then((zoom) => map.easeTo({ center: event.lngLat, zoom: zoom + 0.3 }))
  })

  const doubleClick = useEffectEvent((map: MapLibre, event: MapMouseEvent) => {
    if (!props.draft) return
    event.preventDefault() // It would zoom.
    const { ring, closed } = props.draft
    const corner = pointAt(map, ring, event.point)
    if (!closed && ring.length > 2) props.onDraft?.({ ring, closed: true })
    else if (closed && corner !== -1 && ring.length > 3)
      props.onDraft?.({ ring: ring.toSpliced(corner, 1), closed })
  })

  const grab = useEffectEvent((map: MapLibre, event: MapMouseEvent | MapTouchEvent) => {
    if (!props.draft || ('points' in event && event.points.length > 1)) return
    const { closed } = props.draft
    let { ring } = props.draft
    let corner = pointAt(map, ring, event.point)
    let added: LngLat[] | null = null
    if (corner === -1 && closed) {
      const middles = ring.map((point, index) =>
        middle(point, ring[(index + 1) % ring.length] as LngLat),
      )
      const side = pointAt(map, middles, event.point)
      if (side === -1) return
      corner = side + 1
      added = ring.toSpliced(corner, 0, middles[side] as LngLat)
    }
    if (corner === -1) return
    event.preventDefault() // The map would move instead of the corner.
    let moved = false
    const move = ({ lngLat }: MapMouseEvent | MapTouchEvent) => {
      moved = true
      ring = (added ?? ring).with(corner, [lngLat.lng, lngLat.lat])
      setData('draft', draftToGeoJson({ ring, closed }))
    }
    map.on('mousemove', move)
    map.on('touchmove', move)
    // On the window, because the pointer may leave the map.
    addEventListener(
      'pointerup',
      () => {
        map.off('mousemove', move)
        map.off('touchmove', move)
        if (moved) props.onDraft?.({ ring, closed })
      },
      { once: true },
    )
  })

  const moved = useEffectEvent((map: MapLibre) => {
    const { lng, lat } = map.getCenter()
    props.onFrame?.({ center: [lng, lat], zoom: map.getZoom() })
  })

  const createMap = useEffectEvent((element: HTMLDivElement) => {
    const map = new MapLibre({
      container: element,
      style: STYLES[theme],
      center: props.center,
      zoom: props.zoom,
      attributionControl: {},
      dragRotate: false,
      pitchWithRotate: false,
      maxPitch: 0,
    })
    map.touchZoomRotate.disableRotation()
    return map
  })

  useEffect(() => {
    if (!container.current) return
    const map = createMap(container.current)
    mapRef.current = map
    installImages(map)
    map.addControl(new NavigationControl({ showCompass: false }), 'bottom-right')
    map.addControl(new ScaleControl({ unit: 'metric' }), 'bottom-left')
    let loaded = false
    map.on('style.load', () => {
      loaded = true
      const night = usePreferences.getState().theme === 'dark'
      if (night && !import.meta.env.VITE_MAP_STYLE_DARK) paintNight(map)
      if (!night && !import.meta.env.VITE_MAP_STYLE_LIGHT) paintDay(map)
      addLayers(map)
      setReady((value) => value + 1)
    })
    map.on('error', (event) => {
      if (loaded) return
      console.warn('Base map unavailable, using a plain background', event.error)
      loaded = true
      setBaseFailed(true)
      map.setStyle(blankStyle(usePreferences.getState().theme))
    })
    map.on('click', (event) => click(map, event))
    map.on('dblclick', (event) => doubleClick(map, event))
    map.on('moveend', () => moved(map))
    map.on('mousedown', (event) => grab(map, event))
    map.on('touchstart', (event) => grab(map, event))
    const popup = new Popup({ closeButton: false, closeOnClick: false, offset: 14 })
    const describe: Record<string, (value: Record<string, unknown>) => string> = {
      incidents: (value) => `${String(value.category)}. ${String(value.address ?? value.code)}`,
      density: (value) => `${String(value.total)} incidentes en esta zona`,
    }
    for (const [layer, text] of Object.entries(describe)) {
      map.on('mousemove', layer, (event) => {
        const properties = event.features?.[0]?.properties
        if (properties) popup.setLngLat(event.lngLat).setText(text(properties)).addTo(map)
      })
      map.on('mouseleave', layer, () => popup.remove())
    }
    for (const layer of ['incidents', 'clusters', 'units']) {
      map.on('mouseenter', layer, () => (map.getCanvas().style.cursor = 'pointer'))
      map.on('mouseleave', layer, () => (map.getCanvas().style.cursor = ''))
    }
    const observer = new ResizeObserver(() => map.resize())
    observer.observe(container.current)
    return () => {
      observer.disconnect()
      map.remove()
      mapRef.current = null
    }
  }, [])

  const previousTheme = useRef(theme)
  useEffect(() => {
    if (previousTheme.current === theme) return
    previousTheme.current = theme
    // Layers read their colours from the page, so the theme must be applied first.
    mapRef.current?.setStyle(baseFailed ? blankStyle(theme) : STYLES[theme], { diff: false })
  }, [theme, baseFailed])

  useEffect(() => setData('incidents', asGeoJson(incidents)), [ready, incidents])
  useEffect(() => {
    setData('sectors', asGeoJson(sectors))
    setData('sector-centers', centersOf(sectors))
  }, [ready, sectors])
  useEffect(() => setData('places', asGeoJson(places)), [ready, places])
  useEffect(() => setData('density', asGeoJson(density)), [ready, density])
  useEffect(() => setData('units', unitsToGeoJson(units)), [ready, units])
  useEffect(() => setData('drawing', measureToGeoJson(measure, picked)), [ready, measure, picked])
  useEffect(() => {
    const map = mapRef.current
    if (ready && map?.getLayer('incidents'))
      map.setLayoutProperty('incidents', 'icon-image', incidentIcon(selectedId))
  }, [ready, selectedId])
  useEffect(() => setData('draft', draftToGeoJson(draft)), [ready, draft])
  const showWhole = useEffectEvent((area: Bounds) => {
    if (!focus)
      mapRef.current?.fitBounds(area, {
        // Leaves room for the toolbar.
        padding: { top: 64, right: 28, bottom: 28, left: 28 },
        animate: false,
      })
  })
  useEffect(() => {
    if (bounds) showWhole(bounds)
  }, [bounds])
  useEffect(() => {
    if (focus)
      mapRef.current?.easeTo({
        center: focus.position,
        zoom: Math.max(mapRef.current.getZoom(), 15.8),
      })
  }, [focus])

  return (
    <div className="relative size-full">
      <div
        ref={container}
        role="region"
        aria-label={props.label}
        data-ready={ready > 0}
        className={`size-full ${props.onPick || (draft && !draft.closed) ? '[&_canvas]:cursor-crosshair!' : ''}`}
      />
      {baseFailed && (
        <p className="absolute bottom-10 left-2 rounded-sm bg-panel px-2 py-1 text-[13px] text-muted">
          Cartografía base no disponible. Los datos operacionales siguen activos.
        </p>
      )}
    </div>
  )
}
