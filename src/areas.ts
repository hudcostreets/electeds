/** Pure helpers over areas, shared by the API, the preview cards and the site. */
import { today } from './terms'
import type { Area } from './types'

type Dated = Pick<Area, 'start_date' | 'end_date'>

/** Whether an area is in use on `at`: an earlier map's districts only while that map was. Half-open, like terms. */
export const inUse = (a: Dated, at = today()): boolean =>
  (a.start_date === null || a.start_date <= at) && (a.end_date === null || at < a.end_date)

/** Areas drawn together: the same kind, under the same parent, on the same map. */
export const sameMap = (a: Pick<Area, 'parent_id' | 'kind' | 'start_date'>, b: Pick<Area, 'parent_id' | 'kind' | 'start_date'>): boolean =>
  a.parent_id === b.parent_id && a.kind === b.kind && a.start_date === b.start_date

/** The date to show an area on: `at`, or for an earlier map's district, its map's last day. */
export function shownAt(a: Dated, at = today()): string {
  if (a.end_date === null || at < a.end_date) return at
  const last = new Date(`${a.end_date}T00:00:00Z`)
  last.setUTCDate(last.getUTCDate() - 1)
  return last.toISOString().slice(0, 10)
}

/** SQL for `inUse`, of table alias `t` on the date bound at `at` (`?1`, say). */
export const SQL_IN_USE = (t: string, at: string) =>
  `(${t}.start_date IS NULL OR ${t}.start_date <= ${at}) AND (${t}.end_date IS NULL OR ${at} < ${t}.end_date)`
