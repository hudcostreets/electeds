import { Hono } from 'hono'
import { cors } from 'hono/cors'

interface Env {
  DB: D1Database
  REPO_URL: string
}

interface AreaRow {
  id: string
  kind: string
  name: string
  parent_id: string | null
  boundary_url: string | null
  boundary_current: number | null
  notes: string | null
}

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
  seat_area_id: string
  office_id: string
  office_type: string
  office_name: string
  jurisdiction_id: string
}

interface ChangeRow {
  id: number
  sha: string
  date: string
  subject: string
  op: string
  entity: string
  key: string
  area_id: string | null
  person_id: string | null
  fields: string
}

interface RoleRow {
  person_id: string
  office_id: string
  role: string | null
  title: string | null
  start_date: string | null
  end_date: string | null
  observed_on: string | null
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
  t.id AS term_id, t.person_id, p.name AS person_name, t.party,
  t.start_date, t.end_date, t.observed_on, t.basis, t.notes,
  s.id AS seat_id, s.label AS seat_label, s.area_id AS seat_area_id,
  o.id AS office_id, o.type AS office_type, o.name AS office_name, o.jurisdiction_id`

const TERM_JOINS = `
  FROM terms t
  JOIN seats s ON s.id = t.seat_id
  JOIN offices o ON o.id = s.office_id
  JOIN people p ON p.id = t.person_id`

const today = () => new Date().toISOString().slice(0, 10)

// `?at=YYYY-MM-DD` (default: today) or `?at=all` (no date filter).
function parseAt(at: string | undefined): string | null | Error {
  if (at === undefined) return today()
  if (at === 'all') return null
  return YMD_RE.test(at) ? at : new Error(`bad at=${at}: want YYYY-MM-DD or 'all'`)
}

function shapeTerm(t: TermRow, roles: RoleRow[]) {
  return {
    id: t.term_id,
    person: { id: t.person_id, name: t.person_name },
    party: t.party,
    start_date: t.start_date,
    end_date: t.end_date,
    observed_on: t.observed_on,
    basis: t.basis,
    notes: t.notes,
    office: { id: t.office_id, type: t.office_type, name: t.office_name, jurisdiction_id: t.jurisdiction_id },
    seat: { id: t.seat_id, label: t.seat_label, area_id: t.seat_area_id },
    roles: roles
      .filter(r => r.person_id === t.person_id && r.office_id === t.office_id)
      .map(({ role, title, start_date, end_date, observed_on }) => ({ role, title, start_date, end_date, observed_on })),
  }
}

const app = new Hono<{ Bindings: Env }>()

app.use('*', cors({ origin: '*', allowMethods: ['GET'] }))

app.get('/health', (c) => c.json({ ok: true }))

// An area, its ancestors and children, and the terms of the seats in scope.
app.get('/areas/:id', async (c) => {
  const id = c.req.param('id')
  const at = parseAt(c.req.query('at'))
  if (at instanceof Error) return c.json({ error: at.message }, 400)
  const scope = (c.req.query('scope') ?? 'within') as Scope
  if (!SCOPES.includes(scope)) return c.json({ error: `bad scope=${scope}: want ${SCOPES.join(' | ')}` }, 400)

  const db = c.env.DB
  const area = await db.prepare(`SELECT * FROM areas WHERE id = ?`).bind(id).first<AreaRow>()
  if (!area) return c.json({ error: 'not found' }, 404)
  const ancestors = await db.prepare(`
    ${SCOPE_CTE.covering}
    SELECT a.* FROM areas a JOIN scope s ON s.id = a.id WHERE a.id != ?2`,
  ).bind(null, id).all<AreaRow>()
  const children = await db.prepare(
    `SELECT * FROM areas WHERE parent_id = ? ORDER BY id`,
  ).bind(id).all<AreaRow>()
  const terms = await db.prepare(`
    ${SCOPE_CTE[scope]}
    SELECT ${TERM_COLS} ${TERM_JOINS}
    WHERE s.area_id IN (SELECT id FROM scope) ${at ? `AND ${activeAt('t')}` : ''}
    ORDER BY o.id, s.id, t.start_date, p.name`,
  ).bind(at, id).all<TermRow>()
  const roles = await db.prepare(`
    ${SCOPE_CTE[scope]}
    SELECT r.* FROM roles r
    WHERE r.office_id IN (
      SELECT DISTINCT s.office_id FROM seats s WHERE s.area_id IN (SELECT id FROM scope)
    ) ${at ? `AND ${activeAt('r')}` : ''}`,
  ).bind(at, id).all<RoleRow>()
  return c.json({
    area,
    ancestors: ancestors.results,
    children: children.results,
    at,
    scope,
    terms: terms.results.map(t => shapeTerm(t, roles.results)),
  })
})

// One person, with all their terms (and each term's sources) and roles.
app.get('/people/:id', async (c) => {
  const id = c.req.param('id')
  const db = c.env.DB
  const person = await db.prepare(`SELECT * FROM people WHERE id = ?`).bind(id).first()
  if (!person) return c.json({ error: 'not found' }, 404)
  const terms = await db.prepare(`
    SELECT ${TERM_COLS} ${TERM_JOINS}
    WHERE t.person_id = ?
    ORDER BY COALESCE(t.start_date, t.observed_on, t.end_date)`,
  ).bind(id).all<TermRow>()
  const roles = await db.prepare(
    `SELECT * FROM roles WHERE person_id = ? ORDER BY COALESCE(start_date, observed_on)`,
  ).bind(id).all<RoleRow>()
  const sources = await db.prepare(`
    SELECT ts.term_id, src.url FROM term_sources ts
    JOIN sources src ON src.id = ts.source_id
    JOIN terms t ON t.id = ts.term_id
    WHERE t.person_id = ?
    ORDER BY ts.term_id, src.id`,
  ).bind(id).all<{ term_id: number, url: string }>()
  return c.json({
    person,
    terms: terms.results.map(t => ({
      ...shapeTerm(t, roles.results),
      sources: sources.results.filter(s => s.term_id === t.term_id).map(s => s.url),
    })),
  })
})

// The changelog, newest first: what each commit to the seed files added, removed or
// changed. Filters: `area` (that area and everything under it), `person`, `entity`.
// Pages: `limit` (default 100), then `before=<next>` from the previous page.
app.get('/changes', async (c) => {
  const area = c.req.query('area') ?? null
  const person = c.req.query('person') ?? null
  const entity = c.req.query('entity') ?? null
  if (entity !== null && !ENTITIES.includes(entity)) {
    return c.json({ error: `bad entity=${entity}: want ${ENTITIES.join(' | ')}` }, 400)
  }
  const limit = Number(c.req.query('limit') ?? 100)
  if (!Number.isInteger(limit) || limit < 1 || limit > MAX_LIMIT) {
    return c.json({ error: `bad limit: want 1-${MAX_LIMIT}` }, 400)
  }
  const beforeQ = c.req.query('before')
  const before = beforeQ === undefined ? null : Number(beforeQ)
  if (before !== null && !Number.isInteger(before)) return c.json({ error: `bad before=${beforeQ}` }, 400)

  // `area_id = ?1` too: a removed area is no longer in `areas`, so not in `scope`.
  const rows = await c.env.DB.prepare(`
    WITH RECURSIVE scope(id) AS (
      SELECT id FROM areas WHERE id = ?1
      UNION SELECT a.id FROM areas a JOIN scope s ON a.parent_id = s.id
    )
    SELECT ch.*, cm.date, cm.subject FROM changes ch JOIN commits cm ON cm.sha = ch.sha
    WHERE (?1 IS NULL OR ch.area_id = ?1 OR ch.area_id IN (SELECT id FROM scope))
      AND (?2 IS NULL OR ch.person_id = ?2)
      AND (?3 IS NULL OR ch.entity = ?3)
      AND (?4 IS NULL OR ch.id < ?4)
    ORDER BY ch.id DESC
    LIMIT ?5`,
  ).bind(area, person, entity, before, limit).all<ChangeRow>()
  const changes = rows.results.map(r => ({
    id: r.id,
    commit: { sha: r.sha, date: r.date, subject: r.subject, url: `${c.env.REPO_URL}/commit/${r.sha}` },
    op: r.op,
    entity: r.entity,
    key: r.key,
    area_id: r.area_id,
    person_id: r.person_id,
    fields: JSON.parse(r.fields),
  }))
  return c.json({ changes, next: changes.length === limit ? changes[changes.length - 1].id : null })
})

export default app
