/**
 * Preview cards, drawn on request: `/og/home.png`, `/og/changes.png`, `/og/<area path>.png`, `/og/people/<id>.png`
 * (a few are shown together at `/cards`). Cached at the edge per deploy, data version (the newest changelog commit) and
 * day.
 */
import RESVG from '@resvg/resvg-wasm/index_bg.wasm'
import { getArea, getPerson } from '../api'
import type { Env } from '../env'
import { sameMap, shownAt } from '../areas'
import { listed, sortTerms, today } from '../terms'
import type { Area, PersonResponse } from '../types'
import { areaCard, cardGroups, personCard, siteCard, type CardOpts, type PersonMap } from './card'
import { ensureWasm, FONT_FILES, svgToPng } from './render'
import { bounds, decodeShapes, PAST_SHAPES_PATH, SHAPES_PATH, type Shapes } from './shapes'

export const SITE_DESCRIPTION = 'New Jersey’s elected officials, and the people they appoint: who holds each office, the places they represent, and when that changes.'
const HOME_SUBTITLE = 'From town hall to Congress, and since when'

async function asset(env: Env, origin: string, path: string): Promise<Response> {
  const res = await env.ASSETS.fetch(new Request(new URL(path, origin)))
  // A missing file comes back as the site's HTML (200), not a 404.
  if (!res.ok || (res.headers.get('content-type') ?? '').startsWith('text/html')) throw new Error(`no asset ${path}`)
  return res
}

/** Once per isolate, i.e. per deploy; a failed load is retried. */
function once<T>(load: (env: Env, origin: string) => Promise<T>) {
  let p: Promise<T> | null = null
  return (env: Env, origin: string): Promise<T> => p ??= load(env, origin).catch(e => {
    p = null
    throw e
  })
}

const loadShapes = once<Shapes>(async (env, origin) => {
  const [now, past] = await Promise.all([SHAPES_PATH, PAST_SHAPES_PATH].map(async p => decodeShapes(await (await asset(env, origin, p)).json())))
  return new Map([...now, ...past])
})
const loadFonts = once<Uint8Array[]>((env, origin) =>
  Promise.all(FONT_FILES.map(async f => new Uint8Array(await (await asset(env, origin, f)).arrayBuffer()))))

/** A photo as a `data:` URL, for an SVG `<image>`. */
async function photoUrl(env: Env, origin: string, id: string): Promise<[string, string] | null> {
  try {
    const bytes = new Uint8Array(await (await asset(env, origin, `/photos/${id}.jpg`)).arrayBuffer())
    let bin = ''
    for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000))
    return [id, `data:image/jpeg;base64,${btoa(bin)}`]
  } catch {
    return null  // initials instead
  }
}

/** Photos of the first `max` of `people` who have one. */
const photosOf = async (env: Env, origin: string, people: { id: string, headshot_url: string | null }[], max = 30) => {
  const ids = [...new Set(people.filter(p => p.headshot_url).map(p => p.id))].slice(0, max)
  return new Map((await Promise.all(ids.map(id => photoUrl(env, origin, id)))).filter(x => x !== null))
}

/** Parts of a town or county that officials are elected from; a person card maps the whole, with theirs lit. */
const DIVISIONS = ['ward', 'commissioner_district']

/**
 * What a person's card maps: the biggest area they're elected from now (or were last), any smaller ones lit within it;
 * a ward or commissioner district within its town or county, among the others.
 */
async function personMap(p: PersonResponse, env: Env, shapes: Shapes, siblings: (a: Area) => Promise<Area[]>): Promise<PersonMap | null> {
  const at = today()
  const terms = sortTerms(p.terms, at)
  const now = terms.filter(t => listed(t, at))
  const ids = [...new Set((now.length ? now : terms.slice(0, 1)).map(t => t.seat.area_id))]
  const seats = (await env.DB.prepare(`SELECT * FROM areas WHERE id IN (${ids.map(() => '?').join(', ')})`).bind(...ids).all<Area>()).results
  const part = seats.find(a => DIVISIONS.includes(a.kind) && a.parent_id)
  const size = (a: Area) => {
    const s = shapes.get(a.id)
    if (!s) return -1
    const [w, south, e, n] = bounds(s)
    return (e - w) * (n - south)
  }
  const [biggest] = [...seats].sort((a, b) => size(b) - size(a))
  const center = part ? part.parent_id! : biggest?.id
  if (!center) return null
  const area = await getArea(env.DB, center)
  if (!area) return null
  return {
    area,
    siblings: await siblings(area.area),
    kind: part?.kind,
    lit: part ? seats.filter(a => a.kind === part.kind && a.parent_id === center).map(a => a.id) : seats.filter(a => a.id !== center).map(a => a.id),
  }
}

async function cardSvg(path: string, env: Env, origin: string, shapes: Shapes, o: CardOpts): Promise<string | null> {
  const areas = (where: string, id: string) =>
    env.DB.prepare(`SELECT * FROM areas WHERE ${where} = ?`).bind(id).all<Area>().then(r => r.results)
  if (path === 'home') {
    // The state's card, under the home page's heading.
    const r = await getArea(env.DB, '34', { at: null })
    if (!r) return null
    const photos = await photosOf(env, origin, cardGroups(r).groups.flatMap(g => g.terms.map(t => t.person)))
    return areaCard(r, [], shapes, { ...o, photos }, [], { title: 'Who represents New Jersey', subtitle: HOME_SUBTITLE, size: 40 })
  }
  if (path === 'changes') {
    const [[nj], parts] = await Promise.all([areas('id', '34'), areas('parent_id', '34')])
    const counties = parts.filter(a => a.kind === 'county')
    return siteCard('Recent changes', 'Officials, seats and districts added, removed or corrected', nj, counties, shapes, o)
  }
  const siblings = async (area: Area) =>
    area.parent_id ? (await areas('parent_id', area.parent_id)).filter(a => sameMap(a, area)) : []
  if (path.startsWith('people/')) {
    const p = await getPerson(env.DB, path.slice('people/'.length))
    const m = p && await personMap(p, env, shapes, siblings)
    if (!p || !m) return null
    return personCard(p, m, shapes, { ...o, photos: await photosOf(env, origin, [p.person]) })
  }
  const r = await getArea(env.DB, path, { by: 'path', at: null })
  if (!r) return null
  const above = r.area.kind === 'state' ? null : await getArea(env.DB, r.area.id, { scope: 'overlapping', at: shownAt(r.area) })
  const { groups } = cardGroups(r, above?.terms)
  const photos = await photosOf(env, origin, groups.flatMap(g => g.terms.map(t => t.person)))
  return areaCard(r, await siblings(r.area), shapes, { ...o, photos }, above?.terms)
}

export async function serveCard(url: URL, env: Env, ctx: ExecutionContext): Promise<Response> {
  const path = decodeURIComponent(url.pathname).replace(/^\/og\//, '').replace(/\.png$/, '')
  try {
    const data = await env.DB.prepare(`SELECT sha FROM commits ORDER BY date DESC LIMIT 1`).first<string>('sha')
    const key = new URL(url.pathname, url.origin)
    key.search = new URLSearchParams({
      v: env.CF_VERSION_METADATA?.id ?? 'dev', data: data ?? '', day: new Date().toISOString().slice(0, 10),
    }).toString()
    const hit = await caches.default.match(key)
    if (hit) return hit
    const [shapes, fonts] = await Promise.all([loadShapes(env, url.origin), loadFonts(env, url.origin), ensureWasm(RESVG)])
    const page = path === 'home' ? '' : `/${path}`
    const svg = await cardSvg(path, env, url.origin, shapes, { url: `${url.host}${page}` })
    if (!svg) return new Response('No such card', { status: 404 })
    const res = new Response(svgToPng(svg, fonts), {
      headers: { 'content-type': 'image/png', 'cache-control': 'public, max-age=3600' },
    })
    ctx.waitUntil(caches.default.put(key, res.clone()))
    return res
  } catch (e) {
    console.error(`card ${path}:`, e)
    return new Response('Card failed', { status: 500, headers: { 'cache-control': 'no-store' } })
  }
}
