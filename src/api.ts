/** Read-only JSON API over D1: the whole of `electeds-api.hccs.dev`, and `/api` on the site's host. */
import { Hono } from 'hono'
import { cors } from 'hono/cors'
import type { Env } from './env'
import { personTitle, seatTitle, status, STATUS_ORDER, today } from './terms'
import type {
  Area, AreaRef, AreaResponse, ChangesResponse, CommitsResponse, Entity, Op, Person, PersonResponse, PersonSummary,
  Role, Term, TurnoverResponse,
} from './types'

interface TermRow {
  term_id: number
  person_id: string
  person_name: string
  party: string | null
  start_date: string | null
  end_date: string | null
  observed_on: string | null
  basis: string
  notes: string | null
  seat_id: string
  seat_label: string
  seat_members: number
  seat_area_id: string
  seat_area_name: string
  seat_area_path: string
  office_id: string
  office_type: string
  office_name: string
  jurisdiction_id: string
  jurisdiction_name: string
  jurisdiction_path: string
}

type RoleRow = Role & { person_id: string, office_id: string }

interface ChangeRow {
  id: number
  sha: string
  date: string
  subject: string
  op: Op
  entity: Entity
  key: string
  area_id: string | null
  area_name: string | null
  area_path: string | null
  person_id: string | null
  person_name: string | null
  office_id: string | null
  office_type: string | null
  office_name: string | null
  jurisdiction_name: string | null
  seat_id: string | null
  seat_label: string | null
  fields: string
}

const YMD_RE = /^\d{4}-\d{2}-\d{2}$/
const ENTITIES = ['area', 'office', 'seat', 'person', 'term', 'role']
const MAX_LIMIT = 1000
const SCOPES = ['within', 'covering'] as const
type Scope = typeof SCOPES[number]

// A term (or role) is in effect on date ?1 when it started on or before it (or,
// start unknown, was observed on or before it) and hadn't ended: windows are
// half-open, [start_date, end_date).
const activeAt = (t: string) => `
  (${t}.start_date <= ?1 OR (${t}.start_date IS NULL AND ${t}.observed_on <= ?1))
  AND (${t}.end_date IS NULL OR ?1 < ${t}.end_date)`

// `within`: the area and everything under it (a county's district seats too).
// `covering`: the area and everything above it (who represents a district).
const SCOPE_CTE: Record<Scope, string> = {
  within: `
    WITH RECURSIVE scope(id) AS (
      SELECT id FROM areas WHERE id = ?2
      UNION SELECT a.id FROM areas a JOIN scope s ON a.parent_id = s.id
    )`,
  covering: `
    WITH RECURSIVE scope(id, parent_id) AS (
      SELECT id, parent_id FROM areas WHERE id = ?2
      UNION SELECT a.id, a.parent_id FROM areas a JOIN scope s ON a.id = s.parent_id
    )`,
}

const TERM_COLS = `
  t.id AS term_id, p.id AS person_id, p.name AS person_name, t.party,
  t.start_date, t.end_date, t.observed_on, t.basis, t.notes,
  s.id AS seat_id, s.label AS seat_label, s.members AS seat_members,
  sa.id AS seat_area_id, sa.name AS seat_area_name, sa.path AS seat_area_path,
  o.id AS office_id, o.type AS office_type, o.name AS office_name,
  j.id AS jurisdiction_id, j.name AS jurisdiction_name, j.path AS jurisdiction_path`

const TERM_JOINS = `
  FROM terms t
  JOIN seats s ON s.id = t.seat_id
  JOIN areas sa ON sa.id = s.area_id
  JOIN offices o ON o.id = s.office_id
  JOIN areas j ON j.id = o.jurisdiction_id
  JOIN people p ON p.id = t.person_id`

// `?at=YYYY-MM-DD` (default: today) or `?at=all` (no date filter).
function parseAt(at: string | undefined): string | null | Error {
  if (at === undefined) return today()
  if (at === 'all') return null
  return YMD_RE.test(at) ? at : new Error(`bad at=${at}: want YYYY-MM-DD or 'all'`)
}

function shapeTerm(t: TermRow, roles: RoleRow[]): Term {
  const office = { id: t.office_id, type: t.office_type, name: t.office_name }
  const seat = { id: t.seat_id, label: t.seat_label }
  return {
    id: t.term_id,
    person: { id: t.person_id, name: t.person_name },
    title: seatTitle(office, seat, t.jurisdiction_name),
    party: t.party,
    start_date: t.start_date,
    end_date: t.end_date,
    observed_on: t.observed_on,
    basis: t.basis,
    notes: t.notes,
    office: {
      ...office,
      jurisdiction_id: t.jurisdiction_id,
      jurisdiction: { id: t.jurisdiction_id, name: t.jurisdiction_name, path: t.jurisdiction_path },
    },
    seat: {
      ...seat,
      members: t.seat_members,
      area_id: t.seat_area_id,
      area: { id: t.seat_area_id, name: t.seat_area_name, path: t.seat_area_path },
    },
    roles: roles
      .filter(r => r.person_id === t.person_id && r.office_id === t.office_id)
      .map(({ role, title, start_date, end_date, observed_on }) => ({ role, title, start_date, end_date, observed_on })),
  }
}

/** An area by id (or, `by: 'path'`, by page path), with the terms of the seats in scope. */
export async function getArea(
  db: D1Database,
  key: string,
  { at = today(), scope = 'within', by = 'id' }: { at?: string | null, scope?: Scope, by?: 'id' | 'path' } = {},
): Promise<AreaResponse | null> {
  const area = await db.prepare(`SELECT * FROM areas WHERE ${by} = ?`).bind(key).first<Area>()
  if (!area) return null
  const id = area.id
  // `at` is null for every term, past and future; ?1 is still bound, for numbering.
  const [ancestors, children, terms, roles] = await db.batch([
    db.prepare(`
      WITH RECURSIVE up(id, parent_id, depth) AS (
        SELECT id, parent_id, 0 FROM areas WHERE id = ?1
        UNION ALL SELECT a.id, a.parent_id, up.depth + 1 FROM areas a JOIN up ON a.id = up.parent_id
      )
      SELECT a.* FROM areas a JOIN up ON up.id = a.id WHERE up.depth > 0 ORDER BY up.depth DESC`,
    ).bind(id),
    db.prepare(`SELECT * FROM areas WHERE parent_id = ? ORDER BY id`).bind(id),
    db.prepare(`
      ${SCOPE_CTE[scope]}
      SELECT ${TERM_COLS} ${TERM_JOINS}
      WHERE s.area_id IN (SELECT id FROM scope) ${at ? `AND ${activeAt('t')}` : ''}
      ORDER BY o.id, s.id, t.start_date, p.name`,
    ).bind(at, id),
    db.prepare(`
      ${SCOPE_CTE[scope]}
      SELECT r.* FROM roles r
      WHERE r.office_id IN (
        SELECT DISTINCT s.office_id FROM seats s WHERE s.area_id IN (SELECT id FROM scope)
      ) ${at ? `AND ${activeAt('r')}` : ''}`,
    ).bind(at, id),
  ]) as [D1Result<Area>, D1Result<Area>, D1Result<TermRow>, D1Result<RoleRow>]
  return {
    area,
    ancestors: ancestors.results,
    children: children.results,
    at,
    scope,
    terms: terms.results.map(t => shapeTerm(t, roles.results)),
  }
}

export async function getPerson(db: D1Database, id: string): Promise<PersonResponse | null> {
  const [people, terms, roles, sources] = await db.batch([
    db.prepare(`SELECT * FROM people WHERE id = ?`).bind(id),
    db.prepare(`
      SELECT ${TERM_COLS} ${TERM_JOINS}
      WHERE t.person_id = ?
      ORDER BY COALESCE(t.start_date, t.observed_on, t.end_date)`,
    ).bind(id),
    db.prepare(`SELECT * FROM roles WHERE person_id = ? ORDER BY COALESCE(start_date, observed_on)`).bind(id),
    db.prepare(`
      SELECT ts.term_id, src.url FROM term_sources ts
      JOIN sources src ON src.id = ts.source_id
      JOIN terms t ON t.id = ts.term_id
      WHERE t.person_id = ?
      ORDER BY ts.term_id, src.id`,
    ).bind(id),
  ]) as [D1Result<Person>, D1Result<TermRow>, D1Result<RoleRow>, D1Result<{ term_id: number, url: string }>]
  const person = people.results[0]
  if (!person) return null
  return {
    person,
    terms: terms.results.map(t => ({
      ...shapeTerm(t, roles.results),
      sources: sources.results.filter(s => s.term_id === t.term_id).map(s => s.url),
    })),
  }
}

export const api = new Hono<{ Bindings: Env }>()

api.use('*', cors({ origin: '*', allowMethods: ['GET'] }))

api.get('/health', (c) => c.json({ ok: true }))

// Every area, parents before children.
api.get('/areas', async (c) => {
  const areas = await c.env.DB.prepare(
    `SELECT id, kind, name, parent_id, path FROM areas ORDER BY path`,
  ).all<Pick<Area, 'id' | 'kind' | 'name' | 'parent_id' | 'path'>>()
  return c.json({ areas: areas.results })
})

// An area, its ancestors (broadest first) and children, and the terms of the seats in scope.
api.get('/areas/:id', async (c) => {
  const id = c.req.param('id')
  const at = parseAt(c.req.query('at'))
  if (at instanceof Error) return c.json({ error: at.message }, 400)
  const scope = (c.req.query('scope') ?? 'within') as Scope
  if (!SCOPES.includes(scope)) return c.json({ error: `bad scope=${scope}: want ${SCOPES.join(' | ')}` }, 400)
  const area = await getArea(c.env.DB, id, { at, scope })
  return area ? c.json(area) : c.json({ error: 'not found' }, 404)
})

// Everyone, with the one seat that best identifies them (for search).
api.get('/people', async (c) => {
  const [rows, roles] = await c.env.DB.batch([
    c.env.DB.prepare(`SELECT ${TERM_COLS} ${TERM_JOINS} ORDER BY p.name, p.id`),
    c.env.DB.prepare(`SELECT * FROM roles WHERE role = 'mayor'`),
  ]) as [D1Result<TermRow>, D1Result<RoleRow>]
  const best = new Map<string, Term>()
  for (const row of rows.results) {
    const t = shapeTerm(row, roles.results)
    const prev = best.get(t.person.id)
    if (!prev || STATUS_ORDER[status(t)] < STATUS_ORDER[status(prev)]) best.set(t.person.id, t)
  }
  const people: PersonSummary[] = [...best.values()].map(t => ({
    ...t.person, party: t.party, title: personTitle(t), area: t.seat.area, status: status(t),
  }))
  return c.json({ people })
})

// One person, with all their terms (and each term's sources) and roles.
api.get('/people/:id', async (c) => {
  const person = await getPerson(c.env.DB, c.req.param('id'))
  return person ? c.json(person) : c.json({ error: 'not found' }, 404)
})

// Terms that start or end in [from, to) (default: the 90 days from today), in `area` or anywhere under it.
api.get('/turnover', async (c) => {
  const from = c.req.query('from') ?? today()
  if (!YMD_RE.test(from)) return c.json({ error: `bad from=${from}: want YYYY-MM-DD` }, 400)
  const to = c.req.query('to') ?? new Date(Date.parse(from) + 90 * 86400e3).toISOString().slice(0, 10)
  if (!YMD_RE.test(to)) return c.json({ error: `bad to=${to}: want YYYY-MM-DD` }, 400)
  const area = c.req.query('area') ?? null
  const rows = await c.env.DB.prepare(`
    WITH RECURSIVE scope(id) AS (
      SELECT id FROM areas WHERE id = ?3
      UNION SELECT a.id FROM areas a JOIN scope s ON a.parent_id = s.id
    )
    SELECT ${TERM_COLS} ${TERM_JOINS}
    WHERE ((?1 <= t.start_date AND t.start_date < ?2) OR (?1 <= t.end_date AND t.end_date < ?2))
      AND (?3 IS NULL OR s.area_id IN (SELECT id FROM scope))
    ORDER BY o.id, s.id, COALESCE(t.start_date, ''), p.name`,
  ).bind(from, to, area).all<TermRow>()
  return c.json<TurnoverResponse>({ from, to, terms: rows.results.map(t => shapeTerm(t, [])) })
})

const changeFilters = `
  (?1 IS NULL OR ch.area_id = ?1 OR ch.area_id IN (SELECT id FROM scope))
  AND (?2 IS NULL OR ch.person_id = ?2)
  AND (?3 IS NULL OR ch.entity = ?3)`

// `area_id = ?1` above too: a removed area is no longer in `areas`, so not in `scope`.
const CHANGE_SCOPE = `
  WITH RECURSIVE scope(id) AS (
    SELECT id FROM areas WHERE id = ?1
    UNION SELECT a.id FROM areas a JOIN scope s ON a.parent_id = s.id
  )`

const badEntity = (e: string | null) =>
  e !== null && !ENTITIES.includes(e) ? `bad entity=${e}: want ${ENTITIES.join(' | ')}` : null

// The changelog, newest first: what each commit to the seed files added, removed or
// changed. Filters: `area` (that area and everything under it), `person`, `entity`, `sha`.
// Pages: `limit` (default 100), then `before=<next>` from the previous page.
api.get('/changes', async (c) => {
  const area = c.req.query('area') ?? null
  const person = c.req.query('person') ?? null
  const entity = c.req.query('entity') ?? null
  const sha = c.req.query('sha') ?? null
  const bad = badEntity(entity)
  if (bad) return c.json({ error: bad }, 400)
  const limit = Number(c.req.query('limit') ?? 100)
  if (!Number.isInteger(limit) || limit < 1 || limit > MAX_LIMIT) {
    return c.json({ error: `bad limit: want 1-${MAX_LIMIT}` }, 400)
  }
  const beforeQ = c.req.query('before')
  const before = beforeQ === undefined ? null : Number(beforeQ)
  if (before !== null && !Number.isInteger(before)) return c.json({ error: `bad before=${beforeQ}` }, 400)

  // Keys (`electeds/changes.py`): terms '<seat>/<person>', roles '<office>/<person>/…', others the entity's id.
  const rows = await c.env.DB.prepare(`
    ${CHANGE_SCOPE}
    SELECT ch.*, cm.date, cm.subject, p.name AS person_name, a.name AS area_name, a.path AS area_path,
      se.id AS seat_id, se.label AS seat_label,
      o.id AS office_id, o.type AS office_type, o.name AS office_name, j.name AS jurisdiction_name
    FROM changes ch
    JOIN commits cm ON cm.sha = ch.sha
    LEFT JOIN people p ON p.id = ch.person_id
    LEFT JOIN areas a ON a.id = ch.area_id
    LEFT JOIN seats se ON se.id = CASE ch.entity
      WHEN 'term' THEN substr(ch.key, 1, instr(ch.key, '/') - 1) WHEN 'seat' THEN ch.key END
    LEFT JOIN offices o ON o.id = CASE ch.entity
      WHEN 'role' THEN substr(ch.key, 1, instr(ch.key, '/') - 1) WHEN 'office' THEN ch.key ELSE se.office_id END
    LEFT JOIN areas j ON j.id = o.jurisdiction_id
    WHERE ${changeFilters}
      AND (?4 IS NULL OR ch.id < ?4)
      AND (?6 IS NULL OR ch.sha = ?6)
    ORDER BY ch.id DESC
    LIMIT ?5`,
  ).bind(area, person, entity, before, limit, sha).all<ChangeRow>()
  const changes = rows.results.map(r => ({
    id: r.id,
    commit: { sha: r.sha, date: r.date, subject: r.subject, url: `${c.env.REPO_URL}/commit/${r.sha}` },
    op: r.op,
    entity: r.entity,
    key: r.key,
    area_id: r.area_id,
    person_id: r.person_id,
    area: r.area_id && r.area_name ? { id: r.area_id, name: r.area_name, path: r.area_path } as AreaRef : null,
    person: r.person_id && r.person_name ? { id: r.person_id, name: r.person_name } : null,
    title: changeTitle(r),
    fields: JSON.parse(r.fields),
  }))
  return c.json<ChangesResponse>({ changes, next: changes.length === limit ? changes[changes.length - 1].id : null })
})

function changeTitle(r: ChangeRow): string | null {
  if (!r.office_id || !r.office_type || !r.office_name || !r.jurisdiction_name) return null
  const office = { id: r.office_id, type: r.office_type, name: r.office_name }
  const seat = r.seat_id && r.seat_label ? { id: r.seat_id, label: r.seat_label } : { id: r.office_id, label: '' }
  return seatTitle(office, seat, r.jurisdiction_name)
}

// Commits in the changelog, newest first, with how many changes each made by entity and op.
// Same `area` / `person` / `entity` filters as `/changes`; commits with no matching changes are left out.
api.get('/commits', async (c) => {
  const area = c.req.query('area') ?? null
  const person = c.req.query('person') ?? null
  const entity = c.req.query('entity') ?? null
  const bad = badEntity(entity)
  if (bad) return c.json({ error: bad }, 400)
  const rows = await c.env.DB.prepare(`
    ${CHANGE_SCOPE}
    SELECT cm.sha, cm.date, cm.subject, ch.entity, ch.op, COUNT(*) AS n
    FROM changes ch JOIN commits cm ON cm.sha = ch.sha
    WHERE ${changeFilters}
    GROUP BY cm.sha, ch.entity, ch.op
    ORDER BY MAX(ch.id) DESC`,
  ).bind(area, person, entity).all<{ sha: string, date: string, subject: string, entity: Entity, op: Op, n: number }>()
  // Map order is by each commit's newest change, i.e. newest commit first.
  const commits = new Map<string, CommitsResponse['commits'][number]>()
  for (const { sha, date, subject, entity, op, n } of rows.results) {
    const commit = commits.get(sha) ?? { sha, date, subject, url: `${c.env.REPO_URL}/commit/${sha}`, counts: {} }
    commit.counts[entity] = { ...commit.counts[entity], [op]: n }
    commits.set(sha, commit)
  }
  return c.json<CommitsResponse>({ commits: [...commits.values()] })
})

api.notFound((c) => c.json({ error: 'not found' }, 404))
