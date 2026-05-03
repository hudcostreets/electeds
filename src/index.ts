import { Hono } from 'hono'

interface Env {
  DB: D1Database
}

interface OfficialRow {
  id: number
  full_name: string
  bioguide_id: string | null
  party: string | null
  notes: string | null
}

interface TermRow {
  id: number
  official_id: number
  full_name: string
  office: string
  jurisdiction_geoid: string | null
  jurisdiction_name: string | null
  party: string | null
  start_date: string
  end_date: string | null
  source: string | null
}

const app = new Hono<{ Bindings: Env }>()

app.get('/health', (c) => c.json({ ok: true }))

app.get('/by-geoid/:geoid', async (c) => {
  const geoid = c.req.param('geoid')
  const at = c.req.query('at')
  const rows = at
    ? await c.env.DB.prepare(
        `SELECT t.*, o.full_name FROM terms t
         JOIN officials o ON o.id = t.official_id
         WHERE t.jurisdiction_geoid = ?
           AND t.start_date <= ?
           AND (t.end_date IS NULL OR t.end_date >= ?)
         ORDER BY t.office, t.start_date`,
      ).bind(geoid, at, at).all<TermRow>()
    : await c.env.DB.prepare(
        `SELECT t.*, o.full_name FROM terms t
         JOIN officials o ON o.id = t.official_id
         WHERE t.jurisdiction_geoid = ?
         ORDER BY t.office, t.start_date DESC`,
      ).bind(geoid).all<TermRow>()
  return c.json({ geoid, at: at ?? null, terms: rows.results ?? [] })
})

app.get('/officials/:id', async (c) => {
  const id = Number(c.req.param('id'))
  if (!Number.isFinite(id) || id <= 0) return c.json({ error: 'invalid id' }, 400)
  const official = await c.env.DB.prepare(
    `SELECT * FROM officials WHERE id = ?`,
  ).bind(id).first<OfficialRow>()
  if (!official) return c.json({ error: 'not found' }, 404)
  const terms = await c.env.DB.prepare(
    `SELECT * FROM terms WHERE official_id = ? ORDER BY start_date DESC`,
  ).bind(id).all<TermRow>()
  return c.json({ official, terms: terms.results ?? [] })
})

export default app
