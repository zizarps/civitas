import type { Feature, FeatureCollection } from '../api/types'

export type LngLat = [number, number]
export type Bounds = [west: number, south: number, east: number, north: number]

/** The box around some shapes, whatever their geometry. */
export function boundsOf(features: Pick<FeatureCollection['features'][number], 'geometry'>[]) {
  const bounds: Bounds = [Infinity, Infinity, -Infinity, -Infinity]
  const visit = (value: unknown) => {
    if (!Array.isArray(value)) return
    const [lng, lat] = value as unknown[]
    if (typeof lng !== 'number' || typeof lat !== 'number') return value.forEach(visit)
    bounds[0] = Math.min(bounds[0], lng)
    bounds[1] = Math.min(bounds[1], lat)
    bounds[2] = Math.max(bounds[2], lng)
    bounds[3] = Math.max(bounds[3], lat)
  }
  features.forEach((feature) => visit(feature.geometry.coordinates))
  return Number.isFinite(bounds[0]) ? bounds : null
}

/** A sector being drawn. Its last corner joins the first once it is closed. */
export interface Draft {
  ring: LngLat[]
  closed: boolean
}

/** The corners of a sector, unless it has several parts or holes. */
export function ringOf({ geometry }: Pick<Feature, 'geometry'>): LngLat[] | null {
  const [polygon, ...parts] = geometry.coordinates as LngLat[][][]
  const [ring, ...holes] = polygon ?? []
  return ring && !parts.length && !holes.length ? ring.slice(0, -1) : null
}

export function draftToGeoJson(draft?: Draft | null): GeoJSON.FeatureCollection {
  const { ring = [], closed = false } = draft ?? {}
  const features: GeoJSON.Feature[] = []
  const add = (geometry: GeoJSON.Geometry, properties = {}) =>
    features.push({ type: 'Feature', geometry, properties })
  const outline = closed ? [...ring, ring[0] as LngLat] : ring
  if (ring.length > 2) add({ type: 'Polygon', coordinates: [[...ring, ring[0] as LngLat]] })
  if (ring.length > 1) add({ type: 'LineString', coordinates: outline })
  if (closed)
    ring.forEach((point, index) =>
      add({ type: 'Point', coordinates: middle(point, outline[index + 1] as LngLat) }),
    )
  ring.forEach((coordinates) => add({ type: 'Point', coordinates }, { corner: true }))
  return { type: 'FeatureCollection', features }
}

export const middle = (a: LngLat, b: LngLat): LngLat => [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]

const RADIUS = 6_371_008.8
const radians = (degrees: number) => (degrees * Math.PI) / 180

export function distanceMetres(points: LngLat[]): number {
  let total = 0
  for (let index = 1; index < points.length; index += 1) {
    const [lng1, lat1] = points[index - 1] as LngLat
    const [lng2, lat2] = points[index] as LngLat
    const half =
      Math.sin(radians(lat2 - lat1) / 2) ** 2 +
      Math.cos(radians(lat1)) * Math.cos(radians(lat2)) * Math.sin(radians(lng2 - lng1) / 2) ** 2
    total += 2 * RADIUS * Math.asin(Math.sqrt(half))
  }
  return total
}

export function formatDistance(metres: number | null): string {
  if (metres === null) return 'Sin ubicación'
  if (metres < 1000) return `${Math.round(metres)} m`
  return `${(metres / 1000).toLocaleString('es-CL', { maximumFractionDigits: 1, minimumFractionDigits: 1 })} km`
}
