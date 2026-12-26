export type LngLat = [number, number]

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
