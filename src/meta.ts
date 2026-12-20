/** Page → title, description and preview card, for link unfurls (the site sets its own titles once loaded). */
import { getArea, getPerson } from './api'
import type { Env } from './env'
import { areaSubtitle, ownTerms, shortTitle } from './og/card'
import { SITE_DESCRIPTION } from './og/serve'
import { personTitle, roleTitles, sortTerms, termDates } from './terms'

export interface Meta {
  title: string
  description: string
  /** Card path under `/og/`, without `.png`. */
  card: string
}

/** Null for a page that doesn't exist. */
export async function pageMeta(path: string, env: Env): Promise<Meta | null> {
  const site = env.SITE_NAME
  if (path === '') return { title: `${site}: who represents New Jersey`, description: SITE_DESCRIPTION, card: 'home' }
  if (path === 'changes') {
    return {
      title: `Recent changes · ${site}`,
      description: 'Every official, seat and district added, removed or corrected, newest first.',
      card: 'changes',
    }
  }
  if (path === 'find') {
    return {
      title: `Who represents you · ${site}`,
      description: 'Enter an address in New Jersey to see the officials elected to represent it: town, ward, county and commissioner district.',
      card: 'home',
    }
  }
  if (path.startsWith('people/')) {
    const p = await getPerson(env.DB, path.slice('people/'.length))
    if (!p) return null
    const [main] = sortTerms(p.terms)
    return {
      title: `${p.person.name}: ${personTitle(main)} · ${site}`,
      description: [main.title, ...roleTitles(main.roles), termDates(main)].filter(Boolean).join(' · '),
      card: path,
    }
  }
  const r = await getArea(env.DB, path, { by: 'path' })
  if (!r) return null
  const terms = ownTerms(r)  // `getArea` defaults to today's
  return {
    title: `${r.area.name} elected officials · ${site}`,
    description: terms.length
      ? terms.slice(0, 8).map(t => `${t.person.name} (${shortTitle(t)})`).join(', ') + (terms.length > 8 ? `, and ${terms.length - 8} more` : '')
      : areaSubtitle(r),
    card: path,
  }
}
