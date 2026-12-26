import {
  LngLatBounds,
  Map as MapLibre,
  NavigationControl,
  Popup,
  ScaleControl,
  setWorkerUrl,
  type ExpressionSpecification,
  type GeoJSONSource,
  type MapMouseEvent,
} from 'maplibre-gl'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'
import { useQuery } from '@tanstack/react-query'
import { useEffect, useEffectEvent, useRef, useState } from 'react'
import { api } from '../api/client'
import type { FeatureCollection, Resource } from '../api/types'
import type { LngLat } from '../lib/geo'
import { usePreferences, type Theme } from '../stores'
import { Skeletons } from '../components/ui'
import { installImages } from './images'
import { blankStyle, townStyle } from './town'

setWorkerUrl(workerUrl)

const STYLES: Record<Theme, string> = {
  light: import.meta.env.VITE_MAP_STYLE_LIGHT || 'https://tiles.openfreemap.org/styles/positron',
  dark: import.meta.env.VITE_MAP_STYLE_DARK || 'https://tiles.openfreemap.org/styles/dark',
}
const EMPTY: GeoJSON.FeatureCollection = { type: 'FeatureCollection', features: [] }

/** An invented town brings its own map; a failed download leaves a plain background. */
type Base = { town: FeatureCollection | null; failed: boolean }

const styleFor = ({ town, failed }: Base, theme: Theme) =>
  failed ? blankStyle(theme) : town ? townStyle(town, theme) : STYLES[theme]

export interface MapData {
  incidents?: FeatureCollection
  sectors?: FeatureCollection
  places?: FeatureCollection
  density?: FeatureCollection
  units?: Resource[]
}

interface Props extends MapData {
  center: LngLat
  zoom: number
  label: string
  selectedId?: string | null
  onSelectIncident?: (id: string) => void
  onSelectUnit?: (id: string) => void
  /** When set, clicks report a position instead of selecting. */
  onPick?: (position: LngLat) => void
  picked?: LngLat | null
  measure?: LngLat[]
  focus?: { position: LngLat; at: number } | null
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
    features: asGeoJson(sectors).features.map((feature) => {
      const bounds = new LngLatBounds()
      const { geometry } = feature
      if (geometry.type === 'Polygon')
        geometry.coordinates[0]?.forEach((point) => bounds.extend(point as LngLat))
      if (geometry.type === 'MultiPolygon')
        geometry.coordinates.flat(2).forEach((point) => bounds.extend(point as LngLat))
      return {
        ...feature,
        geometry: { type: 'Point', coordinates: bounds.getCenter().toArray() },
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

function addLayers(map: MapLibre) {
  const empty = { type: 'geojson' as const, data: EMPTY }
  map.addSource('sectors', empty)
  map.addSource('sector-centers', empty)
  map.addSource('density', empty)
  map.addSource('places', empty)
  map.addSource('units', empty)
  map.addSource('drawing', empty)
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
  const town = useQuery({
    queryKey: ['base-map'],
    queryFn: () => api<FeatureCollection | null>('/geo/base-map'),
    staleTime: Infinity,
  })
  if (town.isPending) return <Skeletons rows={1} className="h-40" />
  return <MapCanvas {...props} town={town.data ?? null} townFailed={town.isError} />
}

function MapCanvas(props: Props & { town: FeatureCollection | null; townFailed: boolean }) {
  const container = useRef<HTMLDivElement>(null)
  const mapRef = useRef<MapLibre | null>(null)
  const [ready, setReady] = useState(0)
  const [baseFailed, setBaseFailed] = useState(props.townFailed)
  const theme = usePreferences((state) => state.theme)
  const { incidents, sectors, places, density, units, picked, measure, selectedId, focus } = props

  const click = useEffectEvent((map: MapLibre, event: MapMouseEvent) => {
    if (props.onPick) {
      props.onPick([event.lngLat.lng, event.lngLat.lat])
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

  const createMap = useEffectEvent((element: HTMLDivElement) => {
    const map = new MapLibre({
      container: element,
      style: styleFor({ town: props.town, failed: baseFailed }, theme),
      minZoom: props.town ? 11.5 : 0, // Farther out, the invented countryside would end.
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

  const restyle = useEffectEvent((next: Theme) =>
    mapRef.current?.setStyle(styleFor({ town: props.town, failed: baseFailed }, next), {
      diff: false,
    }),
  )
  const previousTheme = useRef(theme)
  useEffect(() => {
    if (previousTheme.current === theme) return
    previousTheme.current = theme
    // Layers read their colours from the page, so the theme must be applied first.
    restyle(theme)
  }, [theme])

  const setData = (source: string, data: GeoJSON.FeatureCollection) =>
    void mapRef.current?.getSource<GeoJSONSource>(source)?.setData(data)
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
        className={`size-full ${props.onPick ? '[&_canvas]:cursor-crosshair!' : ''}`}
      />
      {baseFailed && (
        <p className="absolute bottom-10 left-2 rounded-sm bg-panel px-2 py-1 text-[13px] text-muted">
          Cartografía base no disponible. Los datos operacionales siguen activos.
        </p>
      )}
    </div>
  )
}
