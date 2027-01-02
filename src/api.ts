/** Read-only JSON API over D1: the whole of `electeds-api.hccs.dev`, and `/api` on the site's host. */
import { Hono } from 'hono'
import { cors } from 'hono/cors'
import type { Env } from './env'
import { SQL_IN_USE } from './areas'
import { officialsCsv } from './csv'
import { boundaryLoader, boxed, locate } from './locate'
import { socials } from './socials'
import { personParty, personTitles, seatTitle, sortTerms, status, today } from './terms'
import type {
  Appointment, Area, AreaRef, AreaResponse, AreaSummary, ChangesResponse, CommitsResponse, Contact, Entity, Op, Overlap, Person, PersonResponse, PersonSummary,
  PointResponse, Role, Scope, Selection, Term, TurnoverResponse,
} from './types'

interface TermRow {
  term_id: number
  person_id: string
  person_name: string
  person_handle: string
  person_label: string
  person_short_name: string
  person_last_name: string
  has_photo: number
  person_wikipedia: string | null
  person_ballotpedia: string | null
  party: string | null
  start_date: string | null
  end_date: string | null
  observed_on: string | null
  since: string | null
  basis: string
  notes: string | null
  seat_id: string
  seat_label: string
  seat_members: number
  seat_position: number
  seat_selection: Selection
  acting: number
  appointed_by: string | null
  appointed_by_name: string | null
  confirmed_by: string | null
  confirmed_by_name: string | null
  ex_officio: string | null
  ex_officio_name: string | null
  appointer_id: string | null
  appointer_name: string | null
  nominated_on: string | null
  confirmed_on: string | null
  expires: string | null
  seat_area_id: string
  seat_area_name: string
  seat_area_path: string
  office_id: string
  office_type: string
  office_name: string
  jurisdiction_id: string
  jurisdiction_name: string
  jurisdiction_path: string
  c_web: string | null
  c_email: string | null
  c_form: string | null
  c_locations: string | null
  c_sources: string | null
  c_checked: string | null
  c_notes: string | null
  oc_web: string | null
  oc_email: string | null
  oc_form: string | null
  oc_locations: string | null
  oc_sources: string | null
  oc_checked: string | null
  oc_notes: string | null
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
  person_handle: string | null
  person_label: string | null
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
const SCOPES: Scope[] = ['within', 'covering', 'overlapping']
// For `/point`, in metres: an address or a phone's location is usually right to within this.
const MARGIN = 30
const MAX_MARGIN = 1000
// `/point` answers change only when the data does (a deploy) or the date does; callers ask once per page view.
const POINT_CACHE = 'public, max-age=3600'

// A term (or role) is in effect on date ?1 when it started on or before it (or,
// start unknown, was observed on or before it) and hadn't ended: windows are
// half-open, [start_date, end_date).
const activeAt = (t: string) => `
  (${t}.start_date <= ?1 OR (${t}.start_date IS NULL AND ${t}.observed_on <= ?1))
  AND (${t}.end_date IS NULL OR ?1 < ${t}.end_date)`

// A district with no boundary lists the places wholly inside it (`covers` in the seeds), and so covers everything in
// them too.
const COVERED_BY = (places: string) => `
  SELECT district_id FROM overlaps
  WHERE share = 1 AND area_id IN (${places}) AND district_id NOT IN (SELECT area_id FROM boundaries)`

// `within`: the area and everything under it (a county's district seats too).
// `covering`: the area and everything above it (who represents a district).
// `overlapping`: those, and the districts it's at least partly in.
const COVERING = `
    WITH RECURSIVE up(id, parent_id) AS (
      SELECT id, parent_id FROM areas WHERE id = ?2
      UNION SELECT a.id, a.parent_id FROM areas a JOIN up ON a.id = up.parent_id
    )`
const SCOPE_CTE: Record<Scope, string> = {
  within: `
    WITH RECURSIVE scope(id) AS (
      SELECT id FROM areas WHERE id = ?2
      UNION SELECT a.id FROM areas a JOIN scope s ON a.parent_id = s.id
    )`,
  covering: `${COVERING}, scope(id) AS (SELECT id FROM up)`,
  overlapping: `${COVERING}, scope(id) AS (
    SELECT id FROM up UNION SELECT district_id FROM overlaps WHERE area_id = ?2 UNION ${COVERED_BY('SELECT id FROM up')}
  )`,
}

const CONTACT_COLS = ['web', 'email', 'form', 'locations', 'sources', 'checked', 'notes'] as const

const TERM_COLS = `
  t.id AS term_id, p.id AS person_id, p.name AS person_name, p.handle AS person_handle, p.label AS person_label,
  p.short_name AS person_short_name, p.last_name AS person_last_name, p.photo_url IS NOT NULL AS has_photo,
  p.wikipedia AS person_wikipedia, p.ballotpedia AS person_ballotpedia, t.party,
  t.start_date, t.end_date, t.observed_on, t.since, t.basis, t.notes,
  s.id AS seat_id, s.label AS seat_label, s.members AS seat_members, s.position AS seat_position, s.selection AS seat_selection,
  t.acting, ao.id AS appointed_by, ao.name AS appointed_by_name, co.id AS confirmed_by, co.name AS confirmed_by_name,
  t.appointer_id, ap.name AS appointer_name, t.nominated_on, t.confirmed_on, t.expires,
  xo.id AS ex_officio, xo.name AS ex_officio_name,
  sa.id AS seat_area_id, sa.name AS seat_area_name, sa.path AS seat_area_path,
  o.id AS office_id, o.type AS office_type, o.name AS office_name,
  j.id AS jurisdiction_id, j.name AS jurisdiction_name, j.path AS jurisdiction_path,
  ${['c', 'oc'].flatMap(c => CONTACT_COLS.map(col => `${c}.${col} AS ${c}_${col}`)).join(', ')}`

const TERM_JOINS = `
  FROM terms t
  JOIN seats s ON s.id = t.seat_id
  JOIN areas sa ON sa.id = s.area_id
  JOIN offices o ON o.id = s.office_id
  JOIN areas j ON j.id = o.jurisdiction_id
  JOIN people p ON p.id = t.person_id
  LEFT JOIN contacts c ON c.office_id = o.id AND c.person_id = p.id
  LEFT JOIN contacts oc ON oc.office_id = o.id AND oc.person_id IS NULL
  LEFT JOIN offices ao ON ao.id = CASE WHEN t.acting THEN t.appointed_by ELSE COALESCE(t.appointed_by, s.appointed_by) END
  LEFT JOIN offices co ON co.id = s.confirmed_by AND NOT t.acting
  LEFT JOIN people ap ON ap.id = t.appointer_id
  LEFT JOIN offices xo ON xo.id = s.ex_officio`

/** Served by the site's host, whichever host the API is called on. */
const headshot = (id: string, hasPhoto: boolean) => hasPhoto ? `https://electeds.hccs.dev/photos/${id}.jpg` : null
const wikipediaUrl = (title: string | null) => title ? `https://en.wikipedia.org/wiki/${encodeURIComponent(title.replaceAll(' ', '_'))}` : null
const ballotpediaUrl = (page: string | null) => page ? `https://ballotpedia.org/${encodeURIComponent(page)}` : null

// `?at=YYYY-MM-DD` (default: today) or `?at=all` (no date filter).
function parseAt(at: string | undefined): string | null | Error {
  if (at === undefined) return today()
  if (at === 'all') return null
  return YMD_RE.test(at) ? at : new Error(`bad at=${at}: want YYYY-MM-DD or 'all'`)
}

/** The `c_` (holder's) or `oc_` (office's own) columns of a term row, if it has a contact. */
function contactOf(t: TermRow, c: 'c' | 'oc'): Contact | null {
  const checked = t[`${c}_checked`]
  if (!checked) return null
  return {
    web: t[`${c}_web`],
    email: t[`${c}_email`],
    form: t[`${c}_form`],
    locations: JSON.parse(t[`${c}_locations`] ?? '[]'),
    sources: JSON.parse(t[`${c}_sources`] ?? '[]'),
    checked,
    notes: t[`${c}_notes`],
  }
}

const named = (id: string | null, name: string | null) => id && name ? { id, name } : null

/** How an appointee got their seat; null for an elected term. */
function appointmentOf(t: TermRow): Appointment | null {
  if (t.seat_selection === 'elected' && !t.appointed_by && !t.acting) return null
  return {
    by: named(t.appointed_by, t.appointed_by_name),
    appointer: named(t.appointer_id, t.appointer_name),
    confirmed_by: named(t.confirmed_by, t.confirmed_by_name),
    ex_officio: named(t.ex_officio, t.ex_officio_name),
    nominated_on: t.nominated_on,
    confirmed_on: t.confirmed_on,
    expires: t.expires,
  }
}

function shapeTerm(t: TermRow, roles: RoleRow[]): Term {
  const office = { id: t.office_id, type: t.office_type, name: t.office_name }
  const seat = { id: t.seat_id, label: t.seat_label }
  return {
    id: t.term_id,
    person: {
      id: t.person_id,
      name: t.person_name,
      handle: t.person_handle,
      label: t.person_label,
      short_name: t.person_short_name,
      last_name: t.person_last_name,
      headshot_url: headshot(t.person_id, !!t.has_photo),
      wikipedia_url: wikipediaUrl(t.person_wikipedia),
      ballotpedia_url: ballotpediaUrl(t.person_ballotpedia),
    },
    title: seatTitle(office, seat, t.jurisdiction_name),
    party: t.party,
    start_date: t.start_date,
    end_date: t.end_date,
    observed_on: t.observed_on,
    since: t.since,
    basis: t.basis,
    notes: t.notes,
    acting: !!t.acting,
    appointment: appointmentOf(t),
    office: {
      ...office,
      jurisdiction_id: t.jurisdiction_id,
      jurisdiction: { id: t.jurisdiction_id, name: t.jurisdiction_name, path: t.jurisdiction_path },
      contact: contactOf(t, 'oc'),
    },
    seat: {
      ...seat,
      members: t.seat_members,
      position: t.seat_position,
      selection: t.seat_selection,
      area_id: t.seat_area_id,
      area: { id: t.seat_area_id, name: t.seat_area_name, path: t.seat_area_path },
    },
    roles: roles
      .filter(r => r.person_id === t.person_id && r.office_id === t.office_id)
      .map(({ role, title, start_date, end_date, observed_on }) => ({ role, title, start_date, end_date, observed_on })),
    contact: contactOf(t, 'c'),
  }
}

/** Queries for the terms of seats on areas in `scope` (a CTE over ?2), in effect on `at`, and their holders' roles. */
function scopedTerms(db: D1Database, scope: string, at: string | null, key: string): D1PreparedStatement[] {
  // `at` is null for every term, past and future; ?1 is still bound, for numbering.
  return [
    db.prepare(`
      ${scope}
      SELECT ${TERM_COLS} ${TERM_JOINS}
      WHERE s.area_id IN (SELECT id FROM scope) ${at ? `AND ${activeAt('t')}` : ''}
      ORDER BY o.id, s.id, t.start_date, p.name`,
    ).bind(at, key),
    db.prepare(`
      ${scope}
      SELECT r.* FROM roles r
      WHERE r.office_id IN (
        SELECT DISTINCT s.office_id FROM seats s WHERE s.area_id IN (SELECT id FROM scope)
      ) ${at ? `AND ${activeAt('r')}` : ''}
      ORDER BY COALESCE(r.start_date, r.observed_on), r.rowid`,
    ).bind(at, key),
  ]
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
  const [ancestors, children, overlaps, terms, roles] = await db.batch([
    db.prepare(`
      WITH RECURSIVE up(id, parent_id, depth) AS (
        SELECT id, parent_id, 0 FROM areas WHERE id = ?1
        UNION ALL SELECT a.id, a.parent_id, up.depth + 1 FROM areas a JOIN up ON a.id = up.parent_id
      )
      SELECT a.* FROM areas a JOIN up ON up.id = a.id WHERE up.depth > 0 ORDER BY up.depth DESC`,
    ).bind(id),
    // An earlier map's districts are only children and overlaps while it was in use (or, `at` null, always).
    db.prepare(`SELECT * FROM areas a WHERE parent_id = ?2 AND (?1 IS NULL OR ${SQL_IN_USE('a', '?1')}) ORDER BY id`).bind(at, id),
    db.prepare(`
      SELECT a.id, a.kind, a.name, a.path, a.start_date, a.end_date, o.share
      FROM overlaps o JOIN areas a ON a.id = CASE o.area_id WHEN ?2 THEN o.district_id ELSE o.area_id END
      WHERE ?2 IN (o.area_id, o.district_id) AND (?1 IS NULL OR ${SQL_IN_USE('a', '?1')})
      ORDER BY o.share DESC, a.id`,
    ).bind(at, id),
    ...scopedTerms(db, SCOPE_CTE[scope], at, id),
  ]) as [D1Result<Area>, D1Result<Area>, D1Result<Overlap>, D1Result<TermRow>, D1Result<RoleRow>]
  return {
    area,
    ancestors: ancestors.results,
    children: children.results,
    overlaps: overlaps.results,
    at,
    scope,
    terms: terms.results.map(t => shapeTerm(t, roles.results)),
  }
}

/** Someone by their page's path (`handle`) or their id: no one's handle is anyone else's id. */
const WHO = `(SELECT id FROM people WHERE handle = ?1 OR id = ?1)`

export async function getPerson(db: D1Database, key: string): Promise<PersonResponse | null> {
  const NAMESAKES = `(SELECT id FROM people WHERE short_key = (SELECT short_key FROM people WHERE id = ${WHO}) AND id != ${WHO})`
  const [people, accounts, namesakes, namesakeRoles, terms, roles, sources, appointees] = await db.batch([
    db.prepare(`SELECT * FROM people WHERE handle = ?1 OR id = ?1`).bind(key),
    db.prepare(`SELECT platform, handle FROM socials WHERE person_id = ${WHO} ORDER BY platform, position`).bind(key),
    db.prepare(`SELECT ${TERM_COLS} ${TERM_JOINS} WHERE t.person_id IN ${NAMESAKES} ORDER BY p.name, p.id`).bind(key),
    db.prepare(`SELECT * FROM roles WHERE person_id IN ${NAMESAKES}`).bind(key),
    db.prepare(`
      SELECT ${TERM_COLS} ${TERM_JOINS}
      WHERE t.person_id = ${WHO}
      ORDER BY COALESCE(t.start_date, t.observed_on, t.end_date)`,
    ).bind(key),
    db.prepare(`SELECT * FROM roles WHERE person_id = ${WHO} ORDER BY COALESCE(start_date, observed_on)`).bind(key),
    db.prepare(`
      SELECT ts.term_id, src.url FROM term_sources ts
      JOIN sources src ON src.id = ts.source_id
      JOIN terms t ON t.id = ts.term_id
      WHERE t.person_id = ${WHO}
      ORDER BY ts.term_id, ts.position`,
    ).bind(key),
    db.prepare(`SELECT ${TERM_COLS} ${TERM_JOINS} WHERE t.appointer_id = ${WHO} ORDER BY COALESCE(t.start_date, t.observed_on)`).bind(key),
  ]) as [
    D1Result<Omit<Person, 'headshot_url' | 'wikipedia_url' | 'ballotpedia_url' | 'socials'>>, D1Result<{ platform: string, handle: string }>,
    D1Result<TermRow>, D1Result<RoleRow>,
    D1Result<TermRow>, D1Result<RoleRow>, D1Result<{ term_id: number, url: string }>, D1Result<TermRow>,
  ]
  const person = people.results[0]
  if (!person) return null
  return {
    person: {
      ...person,
      headshot_url: headshot(person.id, !!person.photo_url),
      wikipedia_url: wikipediaUrl(person.wikipedia),
      ballotpedia_url: ballotpediaUrl(person.ballotpedia),
      socials: socials(accounts.results),
    },
    namesakes: summaries(namesakes.results, namesakeRoles.results),
    terms: terms.results.map(t => ({
      ...shapeTerm(t, roles.results),
      sources: sources.results.filter(s => s.term_id === t.term_id).map(s => s.url),
    })),
    appointees: appointees.results.map(t => shapeTerm(t, [])),
  }
}

export const api = new Hono<{ Bindings: Env }>()

api.use('*', cors({ origin: '*', allowMethods: ['GET'] }))

api.get('/health', (c) => c.json({ ok: true }))

// Every area in use on `at` (default today; `all`: earlier maps' districts too), parents before children.
api.get('/areas', async (c) => {
  const at = parseAt(c.req.query('at'))
  if (at instanceof Error) return c.json({ error: at.message }, 400)
  const areas = await c.env.DB.prepare(
    `SELECT id, kind, name, parent_id, path, geoid, start_date, end_date FROM areas a
     WHERE ?1 IS NULL OR ${SQL_IN_USE('a', '?1')} ORDER BY path`,
  ).bind(at).all<AreaSummary>()
  return c.json({ at, areas: areas.results })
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

// Everyone the area's page lists, as CSV: the seats within it, and those covering or overlapping it.
api.get('/areas/:id/officials.csv', async (c) => {
  const id = c.req.param('id')
  const at = c.req.query('at') ?? today()
  if (!YMD_RE.test(at)) return c.json({ error: `bad at=${at}: want YYYY-MM-DD` }, 400)
  const [within, overlapping] = await Promise.all(
    (['within', 'overlapping'] as const).map(scope => getArea(c.env.DB, id, { at: null, scope })),
  )
  if (!within || !overlapping) return c.json({ error: 'not found' }, 404)
  const terms = [...new Map([...within.terms, ...overlapping.terms].map(t => [t.id, t])).values()]
  c.header('Content-Type', 'text/csv; charset=utf-8')
  c.header('Content-Disposition', `attachment; filename="${within.area.path.replaceAll('/', '-')}-officials-${at}.csv"`)
  return c.body(officialsCsv(terms, at))
})

function coord(v: string | undefined, name: string, limit: number): number | Error {
  const n = Number(v)
  return v?.trim() && Math.abs(n) <= limit ? n : new Error(`bad ${name}=${v ?? ''}: want degrees`)
}

// Who represents a point: the areas it's in and the terms of their seats, plus any areas just across a line from it.
api.get('/point', async (c) => {
  const lat = coord(c.req.query('lat'), 'lat', 90)
  if (lat instanceof Error) return c.json({ error: lat.message }, 400)
  const lon = coord(c.req.query('lon'), 'lon', 180)
  if (lon instanceof Error) return c.json({ error: lon.message }, 400)
  const at = parseAt(c.req.query('at'))
  if (at instanceof Error) return c.json({ error: at.message }, 400)
  const margin = Number(c.req.query('margin') ?? MARGIN)
  if (!(margin >= 0 && margin <= MAX_MARGIN)) return c.json({ error: `bad margin: want 0-${MAX_MARGIN} (metres)` }, 400)

  const point = { lat, lon }
  const found = await locate(await boxed(c.env.DB, point, margin, at), point, margin, boundaryLoader(c.env.ASSETS))
  const ids = JSON.stringify(found.in.map(a => a.id))
  const scope = `
    WITH RECURSIVE up(id, parent_id) AS (
      SELECT id, parent_id FROM areas WHERE id IN (SELECT value FROM json_each(?2))
      UNION SELECT a.id, a.parent_id FROM areas a JOIN up ON a.id = up.parent_id
    ), scope(id) AS (SELECT id FROM up UNION ${COVERED_BY('SELECT id FROM up')})`
  const [areas, terms, roles] = await c.env.DB.batch([
    // Adds the state, which has no boundary of its own.
    c.env.DB.prepare(`${scope.replace('?2', '?1')} SELECT * FROM areas WHERE id IN (SELECT id FROM scope) ORDER BY path`).bind(ids),
    ...scopedTerms(c.env.DB, scope, at, ids),
  ]) as [D1Result<Area>, D1Result<TermRow>, D1Result<RoleRow>]
  c.header('Cache-Control', POINT_CACHE)
  return c.json<PointResponse>({
    lat, lon, at, margin,
    areas: areas.results,
    near: found.near,
    terms: terms.results.map(t => shapeTerm(t, roles.results)),
  })
})

// Everyone, with the one seat that best identifies them (for search).
/** Everyone, each with their current seat (else the next, else the last); or, `name` a short name's slug, those who go by it. */
export async function getPeople(db: D1Database, name: string | null = null): Promise<PersonSummary[]> {
  const [rows, roles] = await db.batch([
    db.prepare(`SELECT ${TERM_COLS} ${TERM_JOINS} WHERE ?1 IS NULL OR p.short_key = ?1 ORDER BY p.name, p.id`).bind(name),
    db.prepare(`SELECT * FROM roles WHERE role = 'mayor'`),
  ]) as [D1Result<TermRow>, D1Result<RoleRow>]
  return summaries(rows.results, roles.results)
}

/** Each person's summary, from their terms' rows (in the order they're first seen) and roles. */
function summaries(rows: TermRow[], roles: RoleRow[]): PersonSummary[] {
  const byPerson = new Map<string, Term[]>()
  for (const row of rows) {
    const t = shapeTerm(row, roles)
    byPerson.set(t.person.id, [...byPerson.get(t.person.id) ?? [], t])
  }
  return [...byPerson.values()].map(terms => {
    const [t] = sortTerms(terms)
    return { ...t.person, party: personParty(terms), title: personTitles(terms), area: t.seat.area, status: status(t) }
  })
}

// `name`: only those who go by that name (its slug: `donald-payne`), as `/donald-payne` lists them.
api.get('/people', async (c) => c.json({ people: await getPeople(c.env.DB, c.req.query('name') ?? null) }))

// One person, by their page's path or their id, with all their terms (and each term's sources) and roles.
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
    SELECT ch.*, cm.date, cm.subject, p.name AS person_name, p.handle AS person_handle, p.label AS person_label,
      a.name AS area_name, a.path AS area_path,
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
    person: r.person_id && r.person_name
      ? { id: r.person_id, name: r.person_name, handle: r.person_handle ?? r.person_id, label: r.person_label ?? r.person_name }
      : null,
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
