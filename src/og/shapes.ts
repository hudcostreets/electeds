/**
 * Area outlines (`www/public/geo/areas.json`, and earlier maps' districts' in `areas-past.json`, from `electeds shapes`)
 * → SVG paths. Shared with the site's maps.
 */
import type { Feature, FeatureCollection, Geometry, Position } from 'geojson'
import { feature } from 'topojson-client'

export type Shape = Feature<Geometry> & { id: string }
export type Shapes = Map<string, Shape>

export const SHAPES_PATH = '/geo/areas.json'
export const PAST_SHAPES_PATH = '/geo/areas-past.json'

export function decodeShapes(topo: unknown): Shapes {
  const t = topo as { objects: Record<string, unknown> }
  const [layer] = Object.values(t.objects)
  const { features } = feature(topo as never, layer as never) as unknown as FeatureCollection
  return new Map(features.map(f => [String(f.id), f as Shape]))
}

export interface Box { x: number, y: number, w: number, h: number }
export type Project = (p: Position) => [number, number]

export function rings(g: Geometry): Position[][] {
  if (g.type === 'Polygon') return g.coordinates
  if (g.type === 'MultiPolygon') return g.coordinates.flat()
  return []
}

/** West, south, east, north. */
export type Bounds = [number, number, number, number]

export function bounds(f: Shape): Bounds {
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity
  for (const [lon, lat] of rings(f.geometry).flat()) {
    x0 = Math.min(x0, lon)
    x1 = Math.max(x1, lon)
    y0 = Math.min(y0, lat)
    y1 = Math.max(y1, lat)
  }
  return [x0, y0, x1, y1]
}

/** Scale that fits bounds in a box; `k`: how much shorter a degree of longitude is than one of latitude. */
function fit([x0, y0, x1, y1]: Bounds, box: Box): { s: number, k: number } {
  const k = Math.cos((y0 + y1) / 2 * Math.PI / 180)
  return { k, s: Math.min(box.w / ((x1 - x0) * k || 1), box.h / ((y1 - y0) || 1)) }
}

/** The part of `frame` to draw for `focus` to take up `share` of the box's width or height; all of it, if it would anyway. */
export function around(focus: Bounds, frame: Bounds, share: number, box: Box): Bounds {
  const { s: full, k } = fit(focus, box)
  const s = full * share
  if (s <= fit(frame, box).s) return frame
  // Centred on it, as far as that keeps within the frame.
  const side = (i: 0 | 1, size: number): [number, number] => {
    const [lo, hi] = [frame[i], frame[i + 2]]
    const mid = size > hi - lo
      ? (lo + hi) / 2
      : Math.min(Math.max((focus[i] + focus[i + 2]) / 2, lo + size / 2), hi - size / 2)
    return [mid - size / 2, mid + size / 2]
  }
  const [x0, x1] = side(0, box.w / s / k)
  const [y0, y1] = side(1, box.h / s)
  return [x0, y0, x1, y1]
}

/** Equirectangular projection (longitudes scaled by cos(lat)) that fits `frame` into `box`. */
export function projector(frame: Bounds, box: Box): Project {
  const [x0, y0, x1, y1] = frame
  const { k, s } = fit(frame, box)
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
