/** Page → title, description and preview card, for link unfurls (the site sets its own titles once loaded). */
import { getArea, getPeople, getPerson } from './api'
import type { Env } from './env'
import { SITE_ALT_NAMES, SITE_NAME } from './site'
import { areaSubtitle, ownTerms, shortTitle } from './og/card'
import { shownAt } from './areas'
import { headline, personHeadline, roleTitles, sortTerms, status, termDates } from './terms'

export const SITE_DESCRIPTION = 'New Jersey’s elected officials, and the people they appoint: who holds each office, the places they represent, and when that changes.'

export interface Meta {
  /** For link previews (`og:title`), which show the site's name (`og:site_name`) beside it. */
  title: string
  /** For the browser tab and search results (`<title>`): the title, then the site's name. */
  tab: string
  description: string
  /** Card path under `/og/`, without `.png`. */
  card: string
}

/** Send the request on: a person's old path (`people/<id>`), or their id where their page is at their short name. */
export interface Redirect {
  redirect: string
  /** Permanent (301) only where the target can't change: `people/x` → `x`. A person's page path can (`paths.py`). */
  permanent: boolean
}

export const titled = (title: string) => ({ title, tab: `${title} · ${SITE_NAME}` })

/** The home page's statement of the site's name, which search engines read (schema.org's `WebSite`). */
export function websiteJsonLd(origin: string): string {
  return JSON.stringify({ '@context': 'https://schema.org', '@type': 'WebSite', name: SITE_NAME, alternateName: SITE_ALT_NAMES, url: `${origin}/` })
}

/** Null for a page that doesn't exist. */
export async function pageMeta(path: string, env: Env): Promise<Meta | Redirect | null> {
  if (path === '') return { ...titled('Who represents New Jersey'), description: SITE_DESCRIPTION, card: 'home' }
  if (path === 'changes') {
    return {
      ...titled('Recent changes'),
      description: 'Every official, seat and district added, removed or corrected, newest first.',
      card: 'changes',
    }
  }
  if (path === 'find') {
    return {
      ...titled('Who represents you'),
      description: 'Enter an address in New Jersey to see the officials elected to represent it, from town council to Congress.',
      card: 'home',
    }
  }
  if (path === 'cards') {
    return {
      ...titled('Preview cards'),
      description: 'The images a link to each page shows when it’s shared.',
      card: 'home',
    }
  }
  if (path.startsWith('people/') && !path.slice('people/'.length).includes('/')) {
    return { redirect: `/${path.slice('people/'.length)}`, permanent: true }
  }
  const all = await getArea(env.DB, path, { by: 'path', at: null })
  if (!all) return path.includes('/') ? null : personMeta(path, env)
  // Those in office today, or on an earlier map's district's last day.
  const r = { ...all, terms: all.terms.filter(t => status(t, shownAt(all.area)) === 'current') }
  const { shown, more } = ownTerms(r, 9)
  return {
    ...titled(`${r.area.name} elected officials`),
    description: shown.length
      ? shown.map(t => `${t.person.label} (${shortTitle(t, r.area.id)})`).join(', ') + (more ? `, and ${more} more` : '')
      : areaSubtitle(r),
    card: path,
  }
}

/** A one-part path that isn't an area's: someone's page, by its path or their id; else those who go by that name. */
async function personMeta(key: string, env: Env): Promise<Meta | Redirect | null> {
  const p = await getPerson(env.DB, key)
  if (p) {
    if (p.person.handle !== key) return { redirect: `/${p.person.handle}`, permanent: false }
    const terms = sortTerms(p.terms)
    // Each office they hold; else their next or last.
    const now = terms.filter(t => status(t) === 'current')
    return {
      ...titled(`${p.person.label}: ${personHeadline(p.terms)}`),
      description: (now.length ? now : terms.slice(0, 1))
        .map(t => [t.acting ? `Acting ${t.title}` : t.title, ...roleTitles(t.roles), termDates(t)].filter(Boolean).join(' · ')).join('; '),
      card: `people/${p.person.id}`,
    }
  }
  const namesakes = await getPeople(env.DB, key)
  if (!namesakes.length) return null
  return {
    ...titled(namesakes[0].short_name),
    description: namesakes.map(n => `${n.label}: ${headline(n.status, n.title)}`).join('; '),
    card: 'home',
  }
}
