/** Area outlines (`www/public/geo/areas.json`, from `electeds shapes`) → SVG paths. Shared with the site's maps. */
import type { Feature, FeatureCollection, Geometry, Position } from 'geojson'
import { feature } from 'topojson-client'

export type Shape = Feature<Geometry> & { id: string }
export type Shapes = Map<string, Shape>

export const SHAPES_PATH = '/geo/areas.json'

export function decodeShapes(topo: unknown): Shapes {
  const t = topo as { objects: Record<string, unknown> }
  const [layer] = Object.values(t.objects)
  const { features } = feature(topo as never, layer as never) as unknown as FeatureCollection
  return new Map(features.map(f => [String(f.id), f as Shape]))
}

export interface Box { x: number, y: number, w: number, h: number }
export type Project = (p: Position) => [number, number]

function rings(g: Geometry): Position[][] {
  if (g.type === 'Polygon') return g.coordinates
  if (g.type === 'MultiPolygon') return g.coordinates.flat()
  return []
}

/** Equirectangular projection (longitudes scaled by cos(lat)) that fits `frame` into `box`. */
export function projector(frame: Shape[], box: Box): Project {
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity
  for (const [lon, lat] of frame.flatMap(f => rings(f.geometry).flat())) {
    x0 = Math.min(x0, lon)
    x1 = Math.max(x1, lon)
    y0 = Math.min(y0, lat)
    y1 = Math.max(y1, lat)
  }
  const k = Math.cos((y0 + y1) / 2 * Math.PI / 180)
  const s = Math.min(box.w / ((x1 - x0) * k || 1), box.h / ((y1 - y0) || 1))
  const ox = box.x + (box.w - (x1 - x0) * k * s) / 2
  const oy = box.y + (box.h - (y1 - y0) * s) / 2
  return ([lon, lat]) => [ox + (lon - x0) * k * s, oy + (y1 - lat) * s]
}

const r1 = (n: number) => Math.round(n * 10) / 10

export function pathD(f: Shape, project: Project): string {
  return rings(f.geometry).map(ring => {
    const pts: string[] = []
    for (const p of ring) {
      const s = project(p).map(r1).join(' ')
      if (s !== pts[pts.length - 1]) pts.push(s)
    }
    return pts.length > 2 ? `M${pts.join('L')}Z` : ''
  }).join('')
}
