import { queryOptions, useInfiniteQuery, useQuery } from '@tanstack/react-query'
import { useMemo } from 'react'
import { decodeShapes, PAST_SHAPES_PATH, SHAPES_PATH, type Shapes } from '../../../src/og/shapes'
import type {
  AreaResponse, AreaSummary, ChangesResponse, CommitsResponse, PersonResponse, PersonSummary, PointResponse, Scope, TurnoverResponse,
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

/** An API query, for `useQuery` or a prefetch; `null` params are left out. */
function apiQuery<T>(path: string, params: Params = {}) {
  const query = new URLSearchParams(
    Object.entries(params).flatMap(([k, v]) => v === null || v === undefined ? [] : [[k, String(v)]]),
  ).toString()
  const url = `/api${path}${query && `?${query}`}`
  return queryOptions({ queryKey: [url], queryFn: () => get<T>(url) })
}

/** An API query; a `null` path waits. */
const useApi = <T,>(path: string | null, params: Params = {}) =>
  useQuery({ ...apiQuery<T>(path ?? '', params), enabled: path !== null })

/** Every area, earlier maps' districts too: pages pick those in use on their date (`inUse`). */
export const useAreas = () => useApi<{ areas: AreaSummary[] }>('/areas', { at: 'all' })
/** Everyone; or, `name` a short name's slug (`donald-payne`), those who go by it. */
export const usePeople = (name: string | null = null) => useApi<{ people: PersonSummary[] }>('/people', { name })
export const personQuery = (id: string) => apiQuery<PersonResponse>(`/people/${encodeURIComponent(id)}`)
export const usePerson = (id: string) => useQuery(personQuery(id))
/** Every term, past and future: pages pick a date client-side. */
export const areaQuery = (id: string, scope: Scope = 'within') => apiQuery<AreaResponse>(`/areas/${id}`, { at: 'all', scope })
export const useArea = (id: string | null, scope: Scope = 'within') =>
  useQuery({ ...areaQuery(id ?? '', scope), enabled: id !== null })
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

/** Outlines; they only change with a deploy. */
const useOutlines = (path: string, enabled: boolean) => useQuery({
  queryKey: [path],
  queryFn: async () => decodeShapes(await get(path)),
  staleTime: Infinity,
  enabled,
})

/** Area outlines: those in use today, and with `past`, earlier maps' districts' too (fetched only then). */
export function useShapes(past = false): { data: Shapes | undefined } {
  const { data: now } = useOutlines(SHAPES_PATH, true)
  const { data: then } = useOutlines(PAST_SHAPES_PATH, past)
  const data = useMemo(() => past ? now && then && new Map([...now, ...then]) : now, [past, now, then])
  return { data }
}
