import { describe, expect, it } from 'vitest'
import { query } from '../api/client'
import {
  boundsOf,
  distanceMetres,
  draftToGeoJson,
  formatDistance,
  ringOf,
  type LngLat,
} from './geo'
import { addDays, dayKey, elapsed, mondayOf, toLocalInput, zonedToUtc } from './time'

const ZONE = 'America/Santiago'

describe('time zone conversion', () => {
  it('uses the summer and winter offsets of Chile', () => {
    expect(zonedToUtc('2026-01-15T08:00', ZONE).toISOString()).toBe('2026-01-15T11:00:00.000Z')
    expect(zonedToUtc('2026-07-15T08:00', ZONE).toISOString()).toBe('2026-07-15T12:00:00.000Z')
  })
  it('round-trips next to a daylight saving change', () => {
    for (const local of ['2026-04-04T20:00', '2026-04-05T07:00', '2026-09-06T07:00'])
      expect(toLocalInput(zonedToUtc(local, ZONE), ZONE)).toBe(local)
  })
  it('assigns late hours to the local day', () => {
    expect(dayKey('2026-01-16T02:30:00Z', ZONE)).toBe('2026-01-15')
  })
})

describe('calendar', () => {
  it('starts weeks on Monday', () => {
    expect(mondayOf('2026-12-27')).toBe('2026-12-21')
    expect(mondayOf('2026-12-21')).toBe('2026-12-21')
    expect(addDays('2026-12-31', 1)).toBe('2027-01-01')
  })
  it('describes elapsed time', () => {
    const now = Date.parse('2026-01-01T12:00:00Z')
    expect(elapsed('2026-01-01T11:59:40Z', now)).toBe('ahora')
    expect(elapsed('2026-01-01T10:55:00Z', now)).toBe('1 h 05')
  })
})

describe('distance', () => {
  it('matches a known degree of latitude', () => {
    expect(
      distanceMetres([
        [-71, -35],
        [-71, -36],
      ]),
    ).toBeCloseTo(111_195, -1)
    expect(distanceMetres([[-71, -35]])).toBe(0)
  })
  it('formats metres and kilometres', () => {
    expect(formatDistance(940)).toBe('940 m')
    expect(formatDistance(null)).toBe('Sin ubicación')
  })
})

it('builds query strings without empty values', () => {
  expect(query({ q: '', status: ['a', 'b'], page: 1, open_only: false })).toBe(
    '?status=a&status=b&page=1',
  )
})

describe('sector outlines', () => {
  const ring: LngLat[] = [
    [0, 0],
    [4, 0],
    [4, 2],
  ]
  const closed = [...ring, [0, 0]]
  const sector = (coordinates: unknown) => ({ geometry: { type: 'MultiPolygon', coordinates } })

  it('edits a sector of one piece and refuses parts and holes', () => {
    expect(ringOf(sector([[closed]]))).toEqual(ring)
    expect(ringOf(sector([[closed], [closed]]))).toBeNull()
    expect(ringOf(sector([[closed, closed]]))).toBeNull()
  })
  it('measures the box around every part', () => {
    expect(boundsOf([sector([[closed], [[[-1, 5]]]])])).toEqual([-1, 0, 4, 5])
    expect(boundsOf([])).toBeNull()
  })
  it('offers the middle of each side only once closed', () => {
    const points = (isClosed: boolean) =>
      draftToGeoJson({ ring, closed: isClosed }).features.filter(
        ({ geometry }) => geometry.type === 'Point',
      ).length
    expect([points(false), points(true)]).toEqual([3, 6])
    expect(draftToGeoJson(null).features).toEqual([])
  })
})
