/**
 * Two hosts, one Worker. `API_HOST` is the JSON API. The site's host serves the React app (`www/`, built to `dist/`)
 * with per-page titles and preview images, the cards themselves (`/og/…png`), and the same API under `/api/`.
 *
 * Files under `/assets`, `/_fonts`, `/geo` and `/photos` skip the Worker (`run_worker_first` in `wrangler.toml`).
 */
import { api } from './api'
import type { Env } from './env'
import { pageMeta, SITE_DESCRIPTION, type Meta } from './meta'
import { serveCard } from './og/serve'

async function servePage(request: Request, url: URL, env: Env): Promise<Response> {
  const res = await env.ASSETS.fetch(request)
  if (!(res.headers.get('content-type') ?? '').includes('text/html')) return res
  const path = decodeURIComponent(url.pathname).replace(/^\/+|\/+$/g, '')
  let meta: Meta | null
  try {
    meta = await pageMeta(path, env)
  } catch (e) {
    // The page still works without its preview: serve it with the site's.
    console.error(`meta ${path}:`, e)
    meta = { title: env.SITE_NAME, tab: env.SITE_NAME, description: SITE_DESCRIPTION, card: 'home' }
  }
  const { title, tab, description, card } = meta ?? { title: 'Not found', tab: `Not found · ${env.SITE_NAME}`, description: SITE_DESCRIPTION, card: 'home' }
  const set = (value: string) => ({ element(el: Element) { el.setAttribute('content', value) } })
  const image = `${url.origin}/og/${card}.png`
  const page = new HTMLRewriter()
    .on('title', { element(el) { el.setInnerContent(tab) } })
    .on('meta[name="description"], meta[property="og:description"], meta[name="twitter:description"]', set(description))
    .on('meta[property="og:title"], meta[name="twitter:title"]', set(title))
    .on('meta[property="og:image"], meta[name="twitter:image"]', set(image))
    .on('meta[property="og:url"]', set(`${url.origin}/${path}`))
    .transform(res)
  return meta ? page : new Response(page.body, { status: 404, headers: page.headers })
}

export default {
  async fetch(request, env, ctx): Promise<Response> {
    const url = new URL(request.url)
    if (url.hostname === env.API_HOST) return api.fetch(request, env, ctx)
    if (url.pathname.startsWith('/api/')) {
      url.pathname = url.pathname.slice('/api'.length)
      return api.fetch(new Request(url, request), env, ctx)
    }
    if (url.pathname.startsWith('/og/') && url.pathname.endsWith('.png')) return serveCard(url, env, ctx)
    return servePage(request, url, env)
  },
} satisfies ExportedHandler<Env>
