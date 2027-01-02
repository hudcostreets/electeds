import type { Position } from 'geojson'
import { expect, test } from 'vitest'
import type { Area, AreaResponse, Role, Term } from '../types'
import { areaSubtitle, cardGroups, colorParts, fitGroups, labelPoint, lanes, ownTerms, PALETTE, parts, shortTitle, SIZES, type Group } from './card'
import type { Shape } from './shapes'

const area = (id: string, name: string, kind: string): Area => ({
  id, kind, name, path: id, parent_id: null, geoid: null, boundary_url: null, boundary_current: null, start_date: null, end_date: null, notes: null,
})
const nj = area('34', 'New Jersey', 'state')
const ld = (n: number) => area(`34-ld-${n}`, `New Jersey Legislative District ${n}`, 'legislative_district')

let ids = 0
const term = (name: string, type: string, where: Area, roles: Role[] = []): Term => ({
  id: ids++, person: { id: name, name, handle: name, label: name, short_name: name, last_name: name, headshot_url: null }, title: '', party: null, basis: 'official', notes: null, roles,
  start_date: '2024-01-09', end_date: null, observed_on: null, since: '2024-01-09', acting: false, appointment: null,
  office: { id: type, type, name: type, jurisdiction_id: '34', jurisdiction: nj },
  seat: {
    id: where === nj ? type : `${type}-${where.id}`, label: where === nj ? 'New Jersey' : where.name.replace(/.* (?=District)/, ''),
    members: 1, position: 0, area_id: where.id, area: where, selection: 'elected',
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
  // A district's towns; the Port District's counties, since it takes in parts of nine.
  const over = (a: Area, share: number) => ({ ...a, share })
  const covered = [over(county, 1), over(area('34003', 'Bergen County', 'county'), 0.59), over(muni('jc', 'Jersey City'), 1), over(old, 1)]
  expect(ids(parts(r(ld(33), [], covered)))).toEqual(['jc'])
  expect(ids(parts(r(area('nynj-port-district', 'Port District', 'port_district'), [], covered)))).toEqual(['34017', '34003'])
})

test('colorParts: neighbours differ, biggest first; a part touching none takes the first color', () => {
  const colors = colorParts([
    { id: 'small', b: [2, 0, 3, 1] },
    { id: 'big', b: [0, 0, 2, 2] },
    { id: 'far', b: [10, 10, 11, 11] },
  ])
  expect(Object.fromEntries(colors)).toEqual({ big: PALETTE[0], small: PALETTE[1], far: PALETTE[0] })
})

const many = (n: number, prefix: string) => Array.from({ length: n }, (_, i) => term(`${prefix}${i}`, 'municipal_council', nj))
const shape = ({ size, groups, cut }: ReturnType<typeof fitGroups>) =>
  ({ size: SIZES.indexOf(size), groups: groups.map(g => [g.label ?? null, g.terms.length, g.strip ?? false]), cut })

test('fitGroups: the biggest size that fits; else later groups as strips of faces; else cut, later groups first', () => {
  expect(shape(fitGroups([{ terms: many(1, 'a') }], 100))).toEqual({ size: 0, groups: [[null, 1, false]], cut: 0 })
  const two = (a: number, b: number): Group[] => [{ terms: many(a, 'a') }, { label: 'Also', terms: many(b, 'b') }]
  // 4 rows of 2 at the biggest two-column size, a label, then 2 rows of 2.
  expect(shape(fitGroups(two(4, 4), 32 + 4 * 62))).toEqual({ size: 1, groups: [[null, 4, false], ['Also', 4, false]], cut: 0 })
  // 12 others don't fit as rows at any size: as two strips of six, under 2 rows at the third size.
  expect(shape(fitGroups(two(4, 12), 290))).toEqual({ size: 2, groups: [[null, 4, false], ['Also', 12, true]], cut: 0 })
  // 20 of its own fill 6 rows of 2 at the smallest size; no room for the label and a strip.
  expect(shape(fitGroups(two(20, 10), 290))).toEqual({ size: 3, groups: [[null, 12, false]], cut: 18 })
})

test('cardGroups: a district’s own, then others, district-wide before statewide, no one twice', () => {
  const [governor, senator, , ld33] = terms
  const house = term('House', 'us_house', area('34-cd-8', 'New Jersey Congressional District 8', 'congressional_district'))
  const names = ({ groups, rest }: ReturnType<typeof cardGroups>) => [groups.map(g => [g.label ?? null, g.terms.map(t => t.person.name)]), rest]
  expect(names(cardGroups(response(ld(33)), [senator, ld33, governor, house]))).toEqual([
    [[null, ['Ld33']], ['Also representing New Jersey Legislative District 33', ['House', 'Governor', 'Senator']]],
    0,
  ])
  // A state's: statewide, then its House delegation; the Legislature is "more".
  expect(names(cardGroups({ ...response(nj), terms: [...terms, house] }))).toEqual([
    [[null, ['Governor', 'Senator']], ['U.S. House', ['House']]],
    2,
  ])
})

test('lanes: a person’s terms by office, current first; titles without "New Jersey"', () => {
  const cd = (n: number, map: string) => area(`34-cd-${n}@${map}`, `District ${n}`, 'congressional_district')
  const at = (t: Term, start: string, end: string | null, title: string): Term => ({ ...t, start_date: start, end_date: end, title })
  const house = [
    at(term('Rep', 'us_house', cd(3, '1984')), '1988-11-08', '1993-01-03', 'U.S. Representative from New Jersey, District 3'),
    at(term('Rep', 'us_house', cd(6, '1992')), '1993-01-05', null, 'U.S. Representative from New Jersey, District 6'),
  ]
  const assembly = at(term('Rep', 'state_assembly', ld(11)), '1984-01-10', '1988-11-08', 'New Jersey Assembly Member, District 11')
  expect(lanes([assembly, ...house], '2026-12-29').map(l => [l.title, l.terms.map(t => t.seat.area_id), l.current])).toEqual([
    ['U.S. Representative, District 6', ['34-cd-6@1992', '34-cd-3@1984'], true],
    ['Assembly Member, District 11', ['34-ld-11'], false],
  ])
})

test('cardGroups: cards list elected officials, not appointees', () => {
  const ag: Term = { ...term('Attorney General', 'attorney_general', nj), seat: { ...term('x', 'attorney_general', nj).seat, selection: 'appointed' } }
  const r: AreaResponse = { ...response(nj), terms: [...terms, ag] }
  expect(cardGroups(r).groups.map(g => g.terms.map(t => t.person.name))).toEqual([['Governor', 'Senator']])
})

test('areaSubtitle: the kind and where, without repeating a name that is the kind', () => {
  const hudson = area('34017', 'Hudson County', 'county')
  const port = area('nynj-port-district', 'Port District', 'port_district')
  const both = area('nynj', 'New York and New Jersey', 'states')
  expect([nj, hudson, ld(33), port, both].map(a => areaSubtitle(response(a)))).toEqual([
    'State',
    'County · New Jersey',
    'Legislative district · New Jersey',
    'New York and New Jersey',
    'Two states',
  ])
  // In New York: its state's name, from its ancestors.
  const ny = area('36', 'New York', 'state')
  const mctd = area('36-mctd', 'Metropolitan Commuter Transportation District', 'transportation_district')
  expect(areaSubtitle({ ...response(mctd), ancestors: [ny] })).toEqual('Transportation district · New York')
})

test('labelPoint: a part’s centroid; for one only partly in the area, the middle of the part that is', () => {
  const square = (id: string, x0: number, y0: number, x1: number, y1: number): Shape =>
    ({ type: 'Feature', id, properties: {}, geometry: { type: 'Polygon', coordinates: [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]] } })
  const flat = (p: Position): [number, number] => [p[0], p[1]]
  const own = square('own', 6, 0, 20, 20)
  expect(labelPoint(square('in', 8, 2, 12, 6), own, flat)).toEqual({ at: [10, 4], room: [4, 4] })
  // The grid point nearest the middle of those in both, and the room theirs span (x from 6.5625 to 9.6875).
  expect(labelPoint(square('part', 0, 0, 10, 10), own, flat)).toEqual({ at: [7.8125, 4.6875], room: [3.75, 10] })
  expect(labelPoint(square('out', -10, 0, -5, 5), own, flat)).toBeNull()
})
