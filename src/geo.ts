/** Is a point in an area, and how far is it from the line? (`www/public/geo/boundaries/`, from `electeds boundaries`) */
import type { MultiPolygon, Position } from 'geojson'

export interface Point { lat: number, lon: number }

const { cos, hypot, max, min, PI } = Math
const M_PER_DEG = 111_320

/** Even-odd, over every ring: holes flip it back. */
export function inside({ lat, lon }: Point, g: MultiPolygon): boolean {
  let odd = false
  for (const ring of g.coordinates.flat()) {
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const [xi, yi] = ring[i], [xj, yj] = ring[j]
      if ((yi > lat) !== (yj > lat) && lon < (xj - xi) * (lat - yi) / (yj - yi) + xi) odd = !odd
    }
  }
  return odd
}

/** Metres from the point to the nearest part of the area's line, on a flat projection around the point. */
export function lineDistance({ lat, lon }: Point, g: MultiPolygon): number {
  const kx = M_PER_DEG * cos(lat * PI / 180)
  const xy = ([x, y]: Position) => [(x - lon) * kx, (y - lat) * M_PER_DEG]
  let best = Infinity
  for (const ring of g.coordinates.flat()) {
    let [ax, ay] = xy(ring[0])
    for (let i = 1; i < ring.length; i++) {
      const [bx, by] = xy(ring[i])
      const dx = bx - ax, dy = by - ay
      const t = max(0, min(1, -(ax * dx + ay * dy) / (dx * dx + dy * dy || 1)))
      best = min(best, hypot(ax + t * dx, ay + t * dy))
      ax = bx
      ay = by
    }
  }
  return best
}

/** Degrees of longitude and latitude that cover `m` metres around `lat`. */
export const degrees = (m: number, lat: number) => ({ lon: m / (M_PER_DEG * cos(lat * PI / 180)), lat: m / M_PER_DEG })
