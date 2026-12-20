import type { MultiPolygon } from 'geojson'
import { expect, test } from 'vitest'
import { inside, lineDistance, type Point } from './geo'
import { locate, type Candidate } from './locate'

// A flat metre grid near the equator-like origin: 1 m = 1/111320° both ways at lat 0.
const M = 1 / 111_320
const box = (x0: number, y0: number, x1: number, y1: number, ...holes: [number, number, number, number][]): MultiPolygon => {
  const ring = ([a, b, c, d]: number[]) => [[a, b], [c, b], [c, d], [a, d], [a, b]].map(([x, y]) => [x * M, y * M])
  return { type: 'MultiPolygon', coordinates: [[[x0, y0, x1, y1], ...holes].map(ring)] }
}
const at = (x: number, y: number): Point => ({ lon: x * M, lat: y * M })

test('inside: holes are out', () => {
  const g = box(0, 0, 100, 100, [40, 40, 60, 60])
  expect([at(10, 10), at(50, 50), at(101, 50), at(50, -1)].map(p => inside(p, g))).toEqual([true, false, false, false])
})

test('lineDistance: to the nearest edge or corner, from either side', () => {
  const g = box(0, 0, 100, 100)
  expect([at(10, 50), at(-30, 50), at(103, 104)].map(p => Math.round(lineDistance(p, g)))).toEqual([10, 30, 5])
})

const area = (id: string, kind: string, parent_id: string, nested: number): Candidate =>
  ({ id, kind, name: id, parent_id, path: id, boundary_url: null, boundary_current: null, notes: null, nested })

const SHAPES: Record<string, MultiPolygon> = {
  hudson: box(0, 0, 1000, 1000),
  bergen: box(0, 1000, 1000, 2000),
  town: box(0, 0, 500, 1000),
  // The wards' own layer stops 10 m short of the town line, and leaves the town's north end (water) out.
  'ward-1': box(0, 0, 250, 600),
  'ward-2': box(250, 0, 490, 600),
  // Overlap by 2 m.
  'd1': box(0, 0, 302, 1000),
  'd2': box(300, 0, 1000, 1000),
}
const AREAS = [
  area('hudson', 'county', 'nj', 0), area('bergen', 'county', 'nj', 0), area('town', 'muni', 'hudson', 1),
  area('ward-1', 'ward', 'town', 1), area('ward-2', 'ward', 'town', 1),
  area('d1', 'district', 'hudson', 1), area('d2', 'district', 'hudson', 1),
]

async function find(x: number, y: number, margin = 30) {
  const r = await locate(AREAS, at(x, y), margin, async id => SHAPES[id])
  return { in: r.in.map(a => a.id), near: r.near.map(n => [n.area.id, n.meters]) }
}

test('locate: county, then town and district, then ward', async () => {
  expect(await find(100, 300)).toEqual({ in: ['hudson', 'town', 'd1', 'ward-1'], near: [] })
  expect(await find(700, 300)).toEqual({ in: ['hudson', 'd2'], near: [] })
})

test('locate: names what is across a nearby line, nearest first', async () => {
  expect(await find(240, 985)).toEqual({ in: ['hudson', 'town', 'd1'], near: [['bergen', 15]] })
  expect(await find(280, 300)).toEqual({ in: ['hudson', 'town', 'd1', 'ward-2'], near: [['d2', 20], ['ward-1', 30]] })
  expect(await find(280, 300, 0)).toEqual({ in: ['hudson', 'town', 'd1', 'ward-2'], near: [] })
})

test('locate: a gap between sources goes to the nearest; open water to none', async () => {
  expect(await find(495, 300)).toEqual({ in: ['hudson', 'town', 'd2', 'ward-2'], near: [] })
  expect(await find(100, 800)).toEqual({ in: ['hudson', 'town', 'd1'], near: [] })
  expect(await find(2000, 300)).toEqual({ in: [], near: [] })
})

test('locate: in two districts at once, the one it is further into', async () => {
  expect(await find(300.5, 300)).toEqual({ in: ['hudson', 'town', 'd1', 'ward-2'], near: [['d2', 0]] })
})
