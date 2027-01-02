/** Omnibar results: places and people, matched locally. */
import { useMemo } from 'react'
import { useNavigate } from 'react-router-dom'
import { useOmnibarEndpoint } from 'use-kbd'
import { inUse } from '../../../src/areas'
import { KIND } from '../../../src/kinds'
import { headline, STATUS_ORDER } from '../../../src/terms'
import { useAreas, usePeople } from '../lib/api'
import { matcher, shortNames, shortNamesOnMap } from '../lib/search'
import { personPath } from './Cards'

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
      keywords: shortNames(a.name),
      why: shortNames(a.name),
      handler: () => navigate(`/${a.path}`),
    })))
  }, [areas, navigate])
  // Those in office first, among equally good matches.
  const officials = useMemo(() => matcher((people?.people ?? []).toSorted((a, b) => STATUS_ORDER[a.status] - STATUS_ORDER[b.status]).map(p => ({
    id: `person:${p.id}`,
    label: p.label,
    description: headline(p.status, p.title),
    group: 'People',
    keywords: [p.name, p.area.name, ...shortNames(p.area.name), ...shortNames(p.title ?? '')],
    why: [...new Set([...shortNamesOnMap(p.title ?? ''), ...shortNamesOnMap(p.area.name), p.area.name, p.name])],
    handler: () => navigate(personPath(p)),
  }))), [people, navigate])
  useOmnibarEndpoint('places', { filter: places, group: 'Places', minQueryLength: 1, pageSize: 10 })
  useOmnibarEndpoint('people', { filter: officials, group: 'People', minQueryLength: 1, pageSize: 10 })
  return null
}
