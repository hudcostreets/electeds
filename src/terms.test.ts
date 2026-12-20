import { expect, test } from 'vitest'
import { personTitle, roleTitles, seatTitle, sortTerms, status, termDates, today } from './terms'
import type { Role, Term } from './types'

const dates = (start_date: string | null, end_date: string | null, observed_on: string | null = null) => ({ start_date, end_date, observed_on })

test('today: New Jersey’s date, not UTC’s', () => {
  expect(['2026-12-20T04:59:59Z', '2026-12-20T05:00:00Z', '2026-07-01T04:00:00Z'].map(t => today(new Date(t))))
    .toEqual(['2026-12-19', '2026-12-20', '2026-07-01'])
})

test('status: windows are half-open', () => {
  const w = dates('2026-01-01', '2027-01-01')
  expect(['2025-12-31', '2026-01-01', '2026-12-31', '2027-01-01'].map(at => status(w, at)))
    .toEqual(['upcoming', 'current', 'current', 'past'])
})

test('status: an unknown start counts from the day it was confirmed', () => {
  const at = ['2026-12-15', '2026-12-16', '2027-01-01']
  expect(at.map(d => status(dates(null, '2027-01-01', '2026-12-16'), d))).toEqual(['unconfirmed', 'current', 'past'])
  expect(at.map(d => status(dates(null, '2027-01-01'), d))).toEqual(['unconfirmed', 'unconfirmed', 'past'])
})

test('termDates', () => {
  const at = '2026-12-19'
  expect([
    dates('2026-01-01', null), dates('2027-01-01', null), dates(null, '2027-01-01', '2026-12-16'),
    dates('2022-01-01', '2026-01-01'), dates(null, '2026-01-01'), dates(null, null, '2026-12-16'),
  ].map(w => termDates(w, at))).toEqual([
    'since Jan 1, 2026', 'takes office Jan 1, 2027', 'leaves Jan 1, 2027',
    'Jan 1, 2022 – Jan 1, 2026', 'until Jan 1, 2026', '',
  ])
})

test('seatTitle', () => {
  const jc = 'Jersey City'
  expect([
    seatTitle({ id: 'm', type: 'mayor', name: 'Mayor of Jersey City' }, { id: 'm', label: jc }, jc),
    seatTitle({ id: 'c', type: 'municipal_council', name: 'City Council' }, { id: 'c-ward-e', label: 'Ward E' }, jc),
    seatTitle({ id: 'b', type: 'county_commissioner', name: 'Board' }, { id: 'b-district-5', label: 'District 5' }, 'Hudson County'),
    seatTitle({ id: 's', type: 'surrogate', name: 'Hudson County Surrogate' }, { id: 's', label: 'Hudson County' }, 'Hudson County'),
  ]).toEqual([
    'Mayor of Jersey City',
    'Jersey City Council Member, Ward E',
    'Hudson County Commissioner, District 5',
    'Hudson County Surrogate',
  ])
})

test('roleTitles: only those in effect', () => {
  const role = (title: string, start: string | null, end: string | null): Role => ({ role: null, title, ...dates(start, end, start ? null : '2026-12-16') })
  expect(roleTitles([role('Chair', null, '2027-01-01'), role('Vice Chair', '2027-01-01', null)], '2026-12-19')).toEqual(['Chair'])
})

const area = { id: 'x', name: 'X', path: 'x' }
const term = (name: string, type: string, label: string, members: number, start: string, roles: Role[] = []): Term => ({
  id: 0, person: { id: name, name, last_name: name, headshot_url: null }, title: `X Commissioner, ${label}`, party: null, basis: 'official', notes: null, roles, ...dates(start, null),
  office: { id: type, type, name: type, jurisdiction_id: 'x', jurisdiction: area },
  seat: { id: `${type}-${label}`, label, members, area_id: 'x', area },
})
const mayor: Role = { role: 'mayor', title: 'Mayor', ...dates('2026-01-01', null) }

test('personTitle: a commissioner chosen as mayor, only while in that role', () => {
  const t = term('Zoe', 'municipal_commission', 'At-large', 5, '2023-01-01', [mayor])
  expect(['2025-12-31', '2026-01-01'].map(at => personTitle(t, at))).toEqual(['X Commissioner, At-large', 'Mayor of X'])
})

test('sortTerms: current first; the mayor leads a commission; wards before at-large', () => {
  expect(sortTerms([
    term('Next', 'mayor', '', 1, '2027-01-01'),
    term('At-large', 'municipal_council', 'At-large', 3, '2026-01-01'),
    term('Ward 10', 'municipal_council', 'Ward 10', 1, '2026-01-01'),
    term('Ward 2', 'municipal_council', 'Ward 2', 1, '2026-01-01'),
    term('Aaron', 'municipal_commission', 'At-large', 5, '2026-01-01'),
    term('Zoe', 'municipal_commission', 'At-large', 5, '2026-01-01', [mayor]),
  ], '2026-12-19').map(t => t.person.name)).toEqual(['Ward 2', 'Ward 10', 'At-large', 'Zoe', 'Aaron', 'Next'])
})

test('seatTitle: state and federal offices', () => {
  const title = (type: string, seat = type, label = 'New Jersey') =>
    seatTitle({ id: type, type, name: type }, { id: seat, label }, 'New Jersey')
  expect([
    title('governor'), title('lieutenant_governor'), title('state_senate', 'ld-33', 'District 33'),
    title('state_assembly', 'ld-33', 'District 33'), title('us_senate'), title('us_house', 'cd-8', 'District 8'),
  ]).toEqual([
    'Governor of New Jersey',
    'Lieutenant Governor of New Jersey',
    'New Jersey State Senator, District 33',
    'New Jersey Assembly Member, District 33',
    'U.S. Senator from New Jersey',
    'U.S. Representative from New Jersey, District 8',
  ])
})
