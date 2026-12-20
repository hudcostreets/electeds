import { useInfiniteQuery, useQuery } from '@tanstack/react-query'
import { decodeShapes, SHAPES_PATH } from '../../../src/og/shapes'
import type {
  Area, AreaResponse, ChangesResponse, CommitsResponse, PersonResponse, PersonSummary, PointResponse, Scope, TurnoverResponse,
} from '../../../src/types'

export class HttpError extends Error {
  constructor(public status: number, url: string) {
    super(`${url}: HTTP ${status}`)
  }
}

async function get<T>(url: string): Promise<T> {
  const res = await fetch(url)
  if (!res.ok) throw new HttpError(res.status, url)
  return res.json()
}

export const YMD_RE = /^\d{4}-\d{2}-\d{2}$/

type Params = Record<string, string | number | null | undefined>

/** An API query; `null` params are left out, and a `null` path waits. */
function useApi<T>(path: string | null, params: Params = {}) {
  const query = new URLSearchParams(
    Object.entries(params).flatMap(([k, v]) => v === null || v === undefined ? [] : [[k, String(v)]]),
  ).toString()
  const url = `/api${path}${query && `?${query}`}`
  return useQuery({ queryKey: [url], queryFn: () => get<T>(url), enabled: path !== null })
}

export type AreaSummary = Pick<Area, 'id' | 'kind' | 'name' | 'parent_id' | 'path'>

export const useAreas = () => useApi<{ areas: AreaSummary[] }>('/areas')
export const usePeople = () => useApi<{ people: PersonSummary[] }>('/people')
export const usePerson = (id: string) => useApi<PersonResponse>(`/people/${encodeURIComponent(id)}`)
/** Every term, past and future: pages pick a date client-side. */
export const useArea = (id: string | null, scope: Scope = 'within') =>
  useApi<AreaResponse>(id && `/areas/${id}`, { at: 'all', scope })
/** Everyone who has represented or will represent a spot. `margin`: how exact it is, in metres. */
export const usePoint = (p: { lat: string, lon: string, margin?: number } | null) =>
  useApi<PointResponse>(p && '/point', {
    lat: p?.lat, lon: p?.lon, at: 'all', margin: p?.margin && Math.round(Math.min(Math.max(p.margin, 30), 1000)),
  })
export const useTurnover = (from: string, to: string) => useApi<TurnoverResponse>('/turnover', { from, to })

export interface ChangeFilter {
  area?: string | null
  person?: string | null
  entity?: string | null
}

export const useCommits = (filter: ChangeFilter) => useApi<CommitsResponse>('/commits', { ...filter })

/** One commit's changes, a page at a time. */
export function useCommitChanges(sha: string, filter: ChangeFilter, enabled: boolean) {
  return useInfiniteQuery({
    queryKey: ['changes', sha, filter],
    initialPageParam: null as number | null,
    queryFn: ({ pageParam }) => {
      const q = new URLSearchParams({ sha, limit: '200' })
      for (const [k, v] of Object.entries(filter)) if (v) q.set(k, v)
      if (pageParam !== null) q.set('before', String(pageParam))
      return get<ChangesResponse>(`/api/changes?${q}`)
    },
    getNextPageParam: last => last.next,
    enabled,
  })
}

/** Area outlines; they only change with a deploy. */
export const useShapes = () => useQuery({
  queryKey: [SHAPES_PATH],
  queryFn: async () => decodeShapes(await get(SHAPES_PATH)),
  staleTime: Infinity,
})
