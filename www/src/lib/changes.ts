/** Changelog entries in words. */
import { fmtDate } from '../../../src/terms'
import type { Change, CommitsResponse, Entity, Op } from '../../../src/types'

export const ENTITY_PLURAL: Record<Entity, string> = {
  term: 'terms', role: 'roles', person: 'people', seat: 'seats', office: 'offices', area: 'areas',
}

const ENTITY_ORDER: Entity[] = ['term', 'role', 'person', 'area', 'office', 'seat']
const OPS: Op[] = ['added', 'changed', 'removed']

const FIELD: Record<string, string> = {
  start_date: 'start', end_date: 'end', observed_on: 'last confirmed', boundary_url: 'boundary source',
  boundary_current: 'boundary is current', photo_url: 'photo', photo_credit: 'photo credit', photo_source: 'photo source',
  photo_license: 'photo license', last_name: 'last name', area_id: 'area',
  parent_id: 'parent', office_id: 'office', seat_id: 'seat', person_id: 'person', jurisdiction_id: 'jurisdiction',
  bioguide_id: 'Bioguide id', geoid: 'Census id', basis: 'checked against',
}

const YMD_RE = /^\d{4}-\d{2}-\d{2}$/

function value(v: unknown): string {
  if (v === null || v === undefined || v === '') return 'none'
  if (typeof v === 'string' && YMD_RE.test(v)) return fmtDate(v)
  return String(v)
}

/** `{end_date: [null, '2027-01-01']}` → `['end: none → Jan 1, 2027']`; lists show what was added and dropped. */
export function fieldChanges(fields: Record<string, unknown>): string[] {
  return Object.entries(fields).map(([k, pair]) => {
    const [a, b] = pair as [unknown, unknown]
    const label = FIELD[k] ?? k
    if (Array.isArray(a) && Array.isArray(b)) {
      const plus = b.filter(x => !a.includes(x)).length
      const minus = a.filter(x => !b.includes(x)).length
      return `${label}: ${[plus && `+${plus}`, minus && `−${minus}`].filter(Boolean).join(' ') || 'reordered'}`
    }
    return `${label}: ${value(a)} → ${value(b)}`
  })
}

/** "187 terms added, 2 terms changed". */
export function summarize(counts: CommitsResponse['commits'][number]['counts']): string {
  return ENTITY_ORDER.flatMap(e => OPS.flatMap(op => {
    const n = counts[e]?.[op]
    return n ? [`${n} ${n === 1 ? e : ENTITY_PLURAL[e]} ${op}`] : []
  })).join(', ')
}

export const total = (counts: CommitsResponse['commits'][number]['counts']): number =>
  Object.values(counts).flatMap(ops => Object.values(ops)).reduce((a, b) => a + b, 0)

/**
 * Display order, minus what a term's own entry already says: a person added with their first term.
 * (A person whose attributes change, or who is removed, still gets an entry.)
 */
export function tidy(changes: Change[]): Change[] {
  const withTerm = new Set(changes.filter(c => c.entity === 'term' && c.op === 'added').map(c => c.person_id))
  return changes
    .filter(c => !(c.entity === 'person' && c.op === 'added' && withTerm.has(c.person_id)))
    .sort((a, b) => ENTITY_ORDER.indexOf(a.entity) - ENTITY_ORDER.indexOf(b.entity) || a.id - b.id)
}
