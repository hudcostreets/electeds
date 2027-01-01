import { readFileSync } from 'node:fs'
import { expect, test } from 'vitest'
import type { Env } from './env'
import { pageMeta, websiteJsonLd } from './meta'

const env = {} as Env

test('pageMeta: link previews leave the site’s name to `og:site_name`; tabs end with it', async () => {
  const titles = await Promise.all(['', 'changes', 'find', 'cards'].map(async path => {
    const m = await pageMeta(path, env)
    return [m?.title, m?.tab]
  }))
  expect(titles).toEqual([
    ['Who represents New Jersey', 'Who represents New Jersey · NJ Electeds DB'],
    ['Recent changes', 'Recent changes · NJ Electeds DB'],
    ['Who represents you', 'Who represents you · NJ Electeds DB'],
    ['Preview cards', 'Preview cards · NJ Electeds DB'],
  ])
})

test('websiteJsonLd: the name search engines show for the site', () => {
  expect(JSON.parse(websiteJsonLd('https://electeds.hccs.dev'))).toEqual({
    '@context': 'https://schema.org',
    '@type': 'WebSite',
    name: 'NJ Electeds DB',
    alternateName: ['Electeds'],
    url: 'https://electeds.hccs.dev/',
  })
})

test('www/index.html: its default tags (those the dev server serves) name the site', () => {
  const html = readFileSync(new URL('../www/index.html', import.meta.url), 'utf8')
  const named = [...html.matchAll(/<title>([^<]*)<\/title>|<meta (?:property|name)="(og:site_name|og:title|twitter:title)" content="([^"]*)"/g)]
    .map(m => m[1] ?? `${m[2]}=${m[3]}`)
  expect(named).toEqual(['NJ Electeds DB', 'og:site_name=NJ Electeds DB', 'og:title=NJ Electeds DB', 'twitter:title=NJ Electeds DB'])
})
