import { expect, test } from 'vitest'
import type { Env } from './env'
import { pageMeta } from './meta'

const env = { SITE_NAME: 'Electeds' } as Env

test('pageMeta: link previews leave the site’s name to `og:site_name`; tabs end with it', async () => {
  const titles = await Promise.all(['', 'changes', 'find', 'cards'].map(async path => {
    const m = await pageMeta(path, env)
    return [m?.title, m?.tab]
  }))
  expect(titles).toEqual([
    ['Who represents New Jersey', 'Electeds: who represents New Jersey'],
    ['Recent changes', 'Recent changes · Electeds'],
    ['Who represents you', 'Who represents you · Electeds'],
    ['Preview cards', 'Preview cards · Electeds'],
  ])
})
