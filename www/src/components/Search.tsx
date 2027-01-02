/** Omnibar results: places and people, matched locally. */
import { useMemo } from 'react'
import { useNavigate } from 'react-router-dom'
import { useOmnibarEndpoint, type EndpointPagination, type OmnibarEntry } from 'use-kbd'
import { inUse } from '../../../src/areas'
import { KIND } from '../../../src/kinds'
import { useAreas, usePeople } from '../lib/api'
import { personPath } from './Cards'

/** "cedeno" finds "Cedeño". */
const fold = (s: string) => s.normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase()

/** Every word must match; names that start with the query come first. */
function matcher(entries: OmnibarEntry[]) {
  const folded = entries.map(entry => ({
    entry, label: fold(entry.label), all: fold([entry.label, entry.description, ...(entry.keywords ?? [])].join(' ')),
  }))
  return (query: string, { offset, limit }: EndpointPagination) => {
    const q = fold(query.trim())
    const words = q.split(/\s+/)
    const rank = (label: string) => label === q ? 0 : label.startsWith(q) ? 1 : label.includes(q) ? 2 : 3
    const hits = folded
      .filter(({ all }) => words.every(w => all.includes(w)))
      .sort((a, b) => rank(a.label) - rank(b.label))
    return { entries: hits.slice(offset, offset + limit).map(h => h.entry), total: hits.length }
  }
}

export function Search() {
  const navigate = useNavigate()
  const { data: areas } = useAreas()
  const { data: people } = usePeople()
  const places = useMemo(() => {
    const byId = new Map(areas?.areas.map(a => [a.id, a]))
    return matcher((areas?.areas ?? []).filter(a => inUse(a)).map(a => ({
      id: `area:${a.id}`,
      label: a.name,
      description: [KIND[a.kind] ?? a.kind, a.parent_id && byId.get(a.parent_id)?.name].filter(Boolean).join(' · '),
      group: 'Places',
      handler: () => navigate(`/${a.path}`),
    })))
  }, [areas, navigate])
  const officials = useMemo(() => matcher((people?.people ?? []).map(p => ({
    id: `person:${p.id}`,
    label: p.label,
    description: { current: '', upcoming: 'Incoming: ', unconfirmed: '', past: 'Former: ' }[p.status] + p.title,
    group: 'People',
    keywords: [p.name, p.area.name],
    handler: () => navigate(personPath(p)),
  }))), [people, navigate])
  useOmnibarEndpoint('places', { filter: places, group: 'Places', minQueryLength: 1, pageSize: 10 })
  useOmnibarEndpoint('people', { filter: officials, group: 'People', minQueryLength: 1, pageSize: 10 })
  return null
}
