/** Which areas a point is in, and which others are just across a line from it. */
import type { MultiPolygon } from 'geojson'
import { degrees, inside, lineDistance, type Point } from './geo'
import { SQL_IN_USE } from './areas'
import type { Area } from './types'

/**
 * Two layers can draw the same line a few metres apart, leaving gaps: a point this close (m) to one of a town's wards,
 * and in none of them, is in that ward.
 */
export const GAP_M = 30

export type Candidate = Area & { /** Whether its parent has a boundary too. */ nested: number }
export type LoadBoundary = (id: string) => Promise<MultiPolygon>

export interface Located {
  /** The areas the point is in. */
  in: Area[]
  /** Areas it isn't in, but within `margin` metres of: the other side of a nearby line. */
  near: { area: Area, meters: number }[]
}

/**
 * Candidates: areas whose bounding box the point is in, or within `margin` of, in use on `at` (null: earlier maps'
 * districts too).
 */
export async function boxed(db: D1Database, { lat, lon }: Point, margin: number, at: string | null): Promise<Candidate[]> {
  const pad = degrees(Math.max(margin, GAP_M), lat)
  const { results } = await db.prepare(`
    SELECT a.*, EXISTS (SELECT 1 FROM boundaries p WHERE p.area_id = a.parent_id) AS nested
    FROM boundaries b JOIN areas a ON a.id = b.area_id
    WHERE b.west - ?3 <= ?1 AND ?1 <= b.east + ?3 AND b.south - ?4 <= ?2 AND ?2 <= b.north + ?4
      AND (?5 IS NULL OR ${SQL_IN_USE('a', '?5')})
    ORDER BY a.id`,
  ).bind(lon, lat, pad.lon, pad.lat, at).all<Candidate>()
  return results
}

/** Works down from the broadest areas, so a ward counts only if the point is in its town. */
export async function locate(candidates: Candidate[], point: Point, margin: number, load: LoadBoundary): Promise<Located> {
  const out: Located = { in: [], near: [] }
  let level = candidates.filter(c => !c.nested)
  while (level.length) {
    const measured = await Promise.all(level.map(async area => {
      const g = await load(area.id)
      return { area, inside: inside(point, g), meters: lineDistance(point, g) }
    }))
    const groups = new Map<string, typeof measured>()
    for (const m of measured) {
      const key = `${m.area.parent_id}/${m.area.kind}/${m.area.start_date}`  // each map's districts apart
      groups.set(key, [...groups.get(key) ?? [], m])
    }
    const found = new Set<string>()
    for (const group of groups.values()) {
      // In two (they overlap by a hair): the one it's further into. In none: the nearest, if this is a gap.
      const hits = group.filter(m => m.inside).sort((a, b) => b.meters - a.meters)
      const gap = group.filter(m => m.area.nested && m.meters <= GAP_M).sort((a, b) => a.meters - b.meters)
      const hit = hits[0] ?? gap[0]
      if (hit) {
        out.in.push(strip(hit.area))
        found.add(hit.area.id)
      }
      for (const m of group) {
        if (m !== hit && (m.inside || m.meters <= margin)) out.near.push({ area: strip(m.area), meters: Math.round(m.inside ? 0 : m.meters) })
      }
    }
    level = candidates.filter(c => c.parent_id !== null && found.has(c.parent_id))
  }
  out.near.sort((a, b) => a.meters - b.meters)
  return out
}

const strip = ({ nested: _, ...area }: Candidate): Area => area

// Boundaries only change with a deploy, which starts new isolates. Loaded ones are kept, not the promises of loading
// them: a promise settles only in the request that made it, so one still pending when its request ended (a client gone,
// or another boundary failing to load) would fail every later request that waited on it.
const cache = new Map<string, MultiPolygon>()

export const boundaryLoader = (assets: Fetcher): LoadBoundary => async id => {
  const hit = cache.get(id)
  if (hit) return hit
  const { geometry } = await (await assets.fetch(`https://assets/geo/boundaries/${id}.json`)).json<{ geometry: MultiPolygon }>()
  cache.set(id, geometry)
  return geometry
}
