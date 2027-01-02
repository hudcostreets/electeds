import { expect, test } from 'vitest'
import { appointment, fmtDate, headline, listed, officeRank, personHeadline, personParty, personTitle, personTitles, roleTitles, seatTitle, sortTerms, status, tenure, termDates, today, ymd } from './terms'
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

test('listed: in office on the date shown, or about to be, looking ahead from today', () => {
  const now = '2026-12-28'
  const [kim, booker, bautista, romano] = [dates('2024-12-09', null), dates('2013-10-31', null), dates('2027-01-01', null), dates(null, '2027-01-01', '2026-12-16')]
  expect([
    [kim, booker, bautista, romano].map(w => listed(w, now, now)),
    [kim, booker, bautista, romano].map(w => listed(w, '2013-01-02', now)),
    [kim, booker, bautista, romano].map(w => listed(w, '2027-01-01', now)),
  ]).toEqual([
    [true, true, true, true],
    [false, false, false, false],
    [true, true, true, false],
  ])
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

test('termDates: `since` is when unbroken service in the office began, on an earlier map', () => {
  const at = '2026-12-19'
  expect([
    { ...dates('2023-01-03', null), since: '1981-01-05' },
    { ...dates('2023-01-03', '2027-01-03'), since: '2019-01-03' },
    { ...dates('2027-01-03', null), since: '2027-01-03' },
    { ...dates('1993-01-05', '2003-01-03'), since: '1981-01-05' },
  ].map(w => termDates(w, at))).toEqual([
    'since Jan 5, 1981', 'since Jan 3, 2019, leaves Jan 3, 2027', 'takes office Jan 3, 2027', 'Jan 5, 1993 – Jan 3, 2003',
  ])
})

test('seatTitle', () => {
  const jc = 'Jersey City'
  expect([
    seatTitle({ id: 'm', type: 'mayor', name: 'Mayor of Jersey City' }, { id: 'm', label: jc }, jc),
    seatTitle({ id: 'c', type: 'municipal_council', name: 'City Council' }, { id: 'c-ward-e', label: 'Ward E' }, jc),
    seatTitle({ id: 'b', type: 'county_commissioner', name: 'Board' }, { id: 'b-district-5', label: 'District 5' }, 'Hudson County'),
    seatTitle({ id: 's', type: 'county_surrogate', name: 'Hudson County Surrogate' }, { id: 's', label: 'Hudson County' }, 'Hudson County'),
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

test('roleTitles: a role with no title of its own goes by its normalized role’s', () => {
  const untitled = (role: string): Role => ({ role, title: null, ...dates('2026-01-01', null) })
  expect(roleTitles([untitled('deputy_director'), { ...untitled('director'), title: 'Chair' }, untitled('mayor')], '2026-12-19'))
    .toEqual(['Deputy Director', 'Chair', 'Mayor'])
})

const area = { id: 'x', name: 'X', path: 'x' }
const term = (name: string, type: string, label: string, members: number, start: string, roles: Role[] = []): Term => ({
  id: 0, person: { id: name, name, handle: name, label: name, short_name: name, last_name: name, headshot_url: null }, title: `X Commissioner, ${label}`, party: null, basis: 'official', notes: null, roles, ...dates(start, null),
  acting: false, appointment: null,
  office: { id: type, type, name: type, jurisdiction_id: 'x', jurisdiction: area },
  seat: { id: `${type}-${label}`, label, members, position: 0, area_id: 'x', area, selection: 'elected' },
})
const mayor: Role = { role: 'mayor', title: 'Mayor', ...dates('2026-01-01', null) }

test('personTitle: a commissioner chosen as mayor, only while in that role', () => {
  const t = term('Zoe', 'municipal_commission', 'At-large', 5, '2023-01-01', [mayor])
  expect(['2025-12-31', '2026-01-01'].map(at => personTitle(t, at))).toEqual(['X Commissioner, At-large', 'Mayor of X'])
})

test('personTitles: every office held (a board’s mayor as mayor); else the next. personParty: the first to have one', () => {
  const senator: Term = { ...term('Sen', 'state_senate', 'District 33', 1, '2008-01-08'), title: 'State Senator, District 33', party: 'D' }
  const mayorOf = term('Com', 'municipal_commission', 'At-large', 5, '2000-07-01', [mayor])
  const rep: Term = { ...term('Rep', 'us_house', 'District 8', 1, '2027-01-03'), title: 'U.S. Representative, District 8' }
  expect([
    personTitles([senator, mayorOf], '2026-12-29'),
    personTitles([rep], '2026-12-29'),
    personTitles([senator, mayorOf, rep], '2027-01-04'),
    personTitles([mayorOf, { ...mayorOf, id: 1 }], '2026-12-29'),
  ]).toEqual([
    'Mayor of X and State Senator, District 33',
    'U.S. Representative, District 8',
    'Mayor of X; State Senator, District 33; and U.S. Representative, District 8',
    'Mayor of X',
  ])
  expect([personParty([mayorOf, senator], '2026-12-29'), personParty([mayorOf], '2026-12-29')]).toEqual(['D', null])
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

test('sortTerms: past terms, latest first', () => {
  const ended = (name: string, start: string, end: string): Term => ({ ...term(name, 'us_house', 'District 4', 1, start), end_date: end })
  expect(sortTerms([
    ended('1972 map', '1981-01-05', '1983-01-03'), ended('2012 map', '2013-01-03', '2023-01-03'),
    term('Today', 'us_house', 'District 4', 1, '2023-01-03'), ended('1992 map', '1993-01-05', '2003-01-03'),
  ], '2026-12-19').map(t => t.person.name)).toEqual(['Today', '2012 map', '1992 map', '1972 map'])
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

test('tenure: whole years, then months, weeks, days', () => {
  expect([
    tenure('2008-01-08', '2026-12-28'),
    tenure('2008-01-08', '2009-01-07'),
    tenure('2008-01-08', '2009-01-08'),
    tenure('2026-01-20', '2026-12-28'),
    tenure('2026-11-28', '2026-12-28'),
    tenure('2026-12-01', '2026-12-28'),
    tenure('2026-12-27', '2026-12-28'),
    tenure('2026-12-28', '2026-12-28'),
  ]).toEqual(['18 yrs', '11 mos', '1 yr', '11 mos', '1 mo', '3 wks', '1 day', '0 days'])
})

test('fmtDate: a day, or only the month or year a source gives', () => {
  expect([fmtDate('1934-06-30'), fmtDate('1934-06'), fmtDate('1934')]).toEqual(['Jun 30, 1934', 'Jun 1934', '1934'])
  expect([ymd('1934-06-30'), ymd('1934-06'), ymd('1934')]).toEqual([[1934, 6, 30], [1934, 6, 1], [1934, 1, 1]])
  expect([tenure('1934', '1960-06-01'), tenure('1934-06', '1935-01-15')]).toEqual(['26 yrs', '7 mos'])
})

test('appointment: who put an appointee there, and when; an acting one; a holdover; nothing for the elected', () => {
  const governor = { id: '34-governor', name: 'Governor of New Jersey' }
  const ag = { id: '34-attorney-general', name: 'Attorney General of New Jersey' }
  const senate = { id: '34-state-senate', name: 'New Jersey Senate' }
  const appointee = (acting: boolean, a: Partial<NonNullable<Term['appointment']>>): Term => ({
    ...term('Pat', 'county_prosecutor', 'X', 1, '2022-03-01'),
    acting,
    appointment: { by: governor, appointer: null, confirmed_by: senate, ex_officio: null, nominated_on: null, confirmed_on: null, expires: null, ...a },
  })
  const murphy = { id: 'phil-murphy', name: 'Phil Murphy' }
  expect(appointment(appointee(false, { appointer: murphy, nominated_on: '2021-12-09', confirmed_on: '2022-02-24', expires: '2027-02-24' }), '2026-12-29')).toEqual([
    'Nominated by Phil Murphy (Governor of New Jersey), Dec 9, 2021',
    'Confirmed by the New Jersey Senate, Feb 24, 2022',
    'Term ends Feb 24, 2027',
  ])
  expect(appointment(appointee(false, { appointer: murphy, expires: '2026-02-24' }), '2026-12-29')).toEqual([
    'Appointed by Phil Murphy (Governor of New Jersey)',
    'Confirmed by the New Jersey Senate',
    'Term expired Feb 24, 2026; serving until a successor takes office',
  ])
  const davenport = { id: 'jennifer-davenport', name: 'Jennifer Davenport' }
  expect(appointment(appointee(true, { by: ag, appointer: davenport, confirmed_by: null }))).toEqual([
    'Acting, designated by Jennifer Davenport (Attorney General of New Jersey), Mar 1, 2022',
  ])
  expect(appointment(appointee(true, { by: null, confirmed_by: null }))).toEqual(['Acting'])
  expect(appointment(term('Zoe', 'mayor', 'X', 1, '2022-01-01'))).toEqual([])
  expect(personTitle({ ...appointee(true, {}), title: 'Hudson County Prosecutor' })).toBe('Acting Hudson County Prosecutor')
})

test('personHeadline: titles said to be former or incoming, where they hold no office now. headline: mid-sentence', () => {
  const rep: Term = { ...term('Rep', 'us_house', 'District 10', 1, '2012-11-15'), title: 'U.S. Representative, District 10', end_date: '2024-04-24' }
  const senator: Term = { ...term('Sen', 'state_senate', 'District 33', 1, '2027-01-12'), title: 'State Senator, District 33' }
  expect([
    personHeadline([rep], '2024-04-23'),
    personHeadline([rep], '2024-04-24'),
    personHeadline([rep, senator], '2026-12-29'),
    personHeadline([rep, senator], '2027-01-12'),
    headline('past', 'U.S. Representative, District 10', true),
    headline('unconfirmed', 'State Senator, District 33'),
  ]).toEqual([
    'U.S. Representative, District 10',
    'Former U.S. Representative, District 10',
    'Incoming State Senator, District 33',
    'State Senator, District 33',
    'former U.S. Representative, District 10',
    'State Senator, District 33',
  ])
})

test('appointment and personTitles: an ex officio seat, and a hired chief', () => {
  const none = { appointer: null, confirmed_by: null, nominated_on: null, confirmed_on: null, expires: null }
  const commissioner = { id: '34-transportation-commissioner', name: 'Commissioner of Transportation' }
  const board = { id: '34-nj-transit-board', name: 'NJ TRANSIT Board of Directors' }
  const cabinet: Term = {
    ...term('Priya', 'state_cabinet', 'X', 1, '2026-01-20'), title: 'Commissioner of Transportation',
    seat: { ...term('x', 'state_cabinet', 'X', 1, '2026-01-20').seat, selection: 'appointed' },
  }
  const ex: Term = {
    ...term('Priya', 'authority_board', 'Commissioner of Transportation (ex officio)', 13, '2026-01-20'),
    title: 'NJ TRANSIT Board of Directors, Commissioner of Transportation (ex officio)',
    seat: { ...term('x', 'authority_board', 'X', 1, '2026-01-20').seat, selection: 'ex_officio' },
    appointment: { ...none, by: null, ex_officio: commissioner },
  }
  const ceo: Term = {
    ...term('Pat', 'authority_executive', 'X', 1, '2026-03-01'),
    seat: { ...term('x', 'authority_executive', 'X', 1, '2026-03-01').seat, selection: 'hired' },
    appointment: { ...none, by: board, ex_officio: null },
  }
  expect([appointment(ex), appointment(ceo)]).toEqual([['Ex officio, as Commissioner of Transportation'], ['Hired by the NJ TRANSIT Board of Directors']])
  expect(personTitles([ex, cabinet], '2026-12-29')).toBe('Commissioner of Transportation')
  expect(personTitles([ex], '2026-12-29')).toBe('NJ TRANSIT Board of Directors, Commissioner of Transportation (ex officio)')
})

test('officeRank: an authority’s chief beside its board', () => {
  expect(['authority_executive', 'authority_board', 'state_cabinet', 'attorney_general'].map(officeRank))
    .toEqual([officeRank('authority_board'), officeRank('authority_board'), officeRank('authority_board') - 1, officeRank('authority_board') - 2])
})

test('sortTerms: a board’s chair, then vice chair, head its list; a county board keeps district order', () => {
  const chair: Role = { role: 'director', title: 'Chair', ...dates('2026-01-01', null) }
  const vice: Role = { role: 'deputy_director', title: 'Vice Chair', ...dates('2026-01-01', null) }
  const board = [
    term('Ann', 'authority_board', 'Governor’s representative', 1, '2020-01-01'),
    term('Bo', 'authority_board', 'Public member', 6, '2020-01-01', [vice]),
    term('Cy', 'authority_board', 'Transportation Commissioner (ex officio)', 1, '2020-01-01', [chair]),
  ]
  expect(sortTerms(board, '2026-12-29').map(t => t.person.name)).toEqual(['Cy', 'Bo', 'Ann'])
  const county = [term('Di', 'county_commissioner', 'District 1', 1, '2020-01-01'), term('Ed', 'county_commissioner', 'District 2', 1, '2020-01-01', [chair])]
  expect(sortTerms(county, '2026-12-29').map(t => t.person.name)).toEqual(['Di', 'Ed'])
})

test('sortTerms: a board’s other seats go in the seeds’ order, not by label or size', () => {
  const seat = (t: Term, position: number): Term => ({ ...t, seat: { ...t.seat, position } })
  const board = [
    seat(term('Gus', 'authority_board', 'Recommended by the riders’ council (non-voting)', 1, '2020-01-01'), 2),
    seat(term('Flo', 'authority_board', 'Recommended by the Mayor', 4, '2020-01-01'), 1),
    seat(term('Hal', 'authority_board', 'Chosen by the Governor', 5, '2020-01-01'), 0),
  ]
  expect(sortTerms(board, '2026-12-29').map(t => t.person.name)).toEqual(['Hal', 'Flo', 'Gus'])
})
