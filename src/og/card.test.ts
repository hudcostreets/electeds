import { expect, test } from 'vitest'
import type { Area, AreaResponse, Role, Term } from '../types'
import { ownTerms, parts, shortTitle } from './card'

const area = (id: string, name: string, kind: string): Area => ({
  id, kind, name, path: id, parent_id: null, geoid: null, boundary_url: null, boundary_current: null, start_date: null, end_date: null, notes: null,
})
const nj = area('34', 'New Jersey', 'state')
const ld = (n: number) => area(`34-ld-${n}`, `New Jersey Legislative District ${n}`, 'legislative_district')

const term = (name: string, type: string, where: Area, roles: Role[] = []): Term => ({
  id: 0, person: { id: name, name, last_name: name, headshot_url: null }, title: '', party: null, basis: 'official', notes: null, roles,
  start_date: '2024-01-09', end_date: null, observed_on: null, since: '2024-01-09',
  office: { id: type, type, name: type, jurisdiction_id: '34', jurisdiction: nj },
  seat: {
    id: where === nj ? type : `${type}-${where.id}`, label: where === nj ? 'New Jersey' : where.name.replace(/.* (?=District)/, ''),
    members: 1, area_id: where.id, area: where,
  },
})

const president: Role = { role: 'director', title: 'Senate President', start_date: '2024-01-09', end_date: null, observed_on: null }
const terms = [
  term('Governor', 'governor', nj), term('Senator', 'us_senate', nj),
  term('Ld22', 'state_senate', ld(22), [president]), term('Ld33', 'state_senate', ld(33)),
]
const response = (a: Area): AreaResponse => ({ area: a, at: '2026-12-20', scope: 'within', ancestors: [], children: [], overlaps: [], terms })
const names = ({ shown, more }: ReturnType<typeof ownTerms>) => [shown.map(t => t.person.name), more]

test('shortTitle: the district on the state’s page, the office on the district’s', () => {
  expect(terms.map(t => shortTitle(t, '34'))).toEqual(['Governor', 'U.S. Senator', 'District 22, Senate President', 'District 33'])
  expect(terms.slice(2).map(t => shortTitle(t, t.seat.area_id))).toEqual(['State Senator, Senate President', 'State Senator'])
})

test('ownTerms: a state’s statewide officials, then how many more there are', () => {
  expect(names(ownTerms(response(nj), 4))).toEqual([['Governor', 'Senator'], 2])
  expect(names(ownTerms(response(nj), 2))).toEqual([['Governor'], 3])
  expect(names(ownTerms(response(ld(33)), 4))).toEqual([['Ld33'], 0])
})

test('parts: what a close-up outlines, by the kind of area', () => {
  const county = area('34017', 'Hudson County', 'county')
  const muni = (id: string, name: string) => ({ ...area(id, name, 'muni'), parent_id: '34017' })
  const ward = { ...area('w', 'Jersey City Ward E', 'ward'), parent_id: 'jc' }
  const old = { ...muni('gone', 'Gone'), end_date: '2000-01-01' }
  const r = (a: Area, children: Area[], overlaps: AreaResponse['overlaps'] = []): AreaResponse =>
    ({ area: a, at: '2026-12-20', scope: 'within', ancestors: [], children, overlaps, terms: [] })
  const ids = (as: { id: string }[]) => as.map(a => a.id)
  expect(ids(parts(r(county, [muni('jc', 'Jersey City'), muni('hob', 'Hoboken'), old, area('cd1', 'District 1', 'commissioner_district')])))).toEqual(['jc', 'hob'])
  expect(ids(parts(r(muni('jc', 'Jersey City'), [ward])))).toEqual(['w'])
})
