/**
 * Preview cards, drawn on request: `/og/home.png`, `/og/changes.png`, `/og/<area path>.png`, `/og/people/<id>.png`.
 * Cached at the edge per deploy, data version (the newest changelog commit) and day.
 */
import RESVG from '@resvg/resvg-wasm/index_bg.wasm'
import { getArea, getPerson } from '../api'
import type { Env } from '../env'
import { sameMap } from '../areas'
import { sortTerms } from '../terms'
import type { Area } from '../types'
import { areaCard, personCard, siteCard, type CardOpts } from './card'
import { ensureWasm, FONT_FILES, svgToPng } from './render'
import { decodeShapes, PAST_SHAPES_PATH, SHAPES_PATH, type Shapes } from './shapes'

export const SITE_DESCRIPTION = 'Who holds each elected office in New Jersey, the places they represent, and when that changes.'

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

async function cardSvg(path: string, env: Env, shapes: Shapes, o: CardOpts): Promise<string | null> {
  const areas = (where: string, id: string) =>
    env.DB.prepare(`SELECT * FROM areas WHERE ${where} = ?`).bind(id).all<Area>().then(r => r.results)
  if (path === 'home' || path === 'changes') {
    const [[nj], parts] = await Promise.all([areas('id', '34'), areas('parent_id', '34')])
    const counties = parts.filter(a => a.kind === 'county')
    return path === 'home'
      ? siteCard('Who represents New Jersey', SITE_DESCRIPTION, nj, counties, shapes, o)
      : siteCard('Recent changes', 'Officials, seats and districts added, removed or corrected', nj, counties, shapes, o)
  }
  const siblings = async (area: Area) =>
    area.parent_id ? (await areas('parent_id', area.parent_id)).filter(a => sameMap(a, area)) : []
  if (path.startsWith('people/')) {
    const p = await getPerson(env.DB, path.slice('people/'.length))
    const seat = p && await getArea(env.DB, sortTerms(p.terms)[0].seat.area_id)
    return seat && personCard(p, seat, await siblings(seat.area), shapes, o)
  }
  const r = await getArea(env.DB, path, { by: 'path', at: null })
  return r && areaCard(r, await siblings(r.area), shapes, o)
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
    const svg = await cardSvg(path, env, shapes, { site: env.SITE_NAME, host: url.host })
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
