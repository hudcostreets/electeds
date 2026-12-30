import { expect, test } from 'vitest'
import { officialsCsv } from './csv'
import type { AreaRef, Contact, Role, Term } from './types'

const hudson: AreaRef = { id: '34017', name: 'Hudson County', path: 'nj/hudson' }
const nj: AreaRef = { id: '34', name: 'New Jersey', path: 'nj' }

const term = (
  name: string,
  office: { type: string, jurisdiction: AreaRef },
  seat: string | null,
  dates: { start?: string, end?: string, observed?: string, since?: string },
  roles: Role[] = [],
  contact: Contact | null = null,
): Term => {
  const id = name.toLowerCase().replace(/\W+/g, '-')
  const officeId = `${office.jurisdiction.id}-${office.type}`
  return {
    id: 0, person: { id, name, last_name: name, headshot_url: null }, title: '', party: 'D', basis: 'official', notes: null, roles,
    acting: false, appointment: null,
    start_date: dates.start ?? null, end_date: dates.end ?? null, observed_on: dates.observed ?? null, since: dates.since ?? dates.start ?? null,
    office: {
      id: officeId, type: office.type, name: office.type, jurisdiction_id: office.jurisdiction.id, jurisdiction: office.jurisdiction, contact: null,
    },
    contact,
    seat: {
      id: seat ? `${officeId}-${seat}` : officeId, label: seat ?? office.jurisdiction.name, members: 1,
      area_id: office.jurisdiction.id, area: office.jurisdiction, selection: 'elected',
    },
  }
}
const commissioners = { type: 'county_commissioner', jurisdiction: hudson }
const chair: Role = { role: 'director', title: 'Chair', start_date: null, end_date: '2027-01-01', observed_on: '2026-12-16' }

const terms = [
  term('Andy Kim', { type: 'us_senate', jurisdiction: nj }, null, { start: '2024-12-09' }),
  term('Ron Bautista', commissioners, 'District 5', { start: '2027-01-01' }),
  term('Anthony L. Romano', commissioners, 'District 5', { end: '2027-01-01', observed: '2026-12-16' }, [chair]),
  term('Kenneth Kopacz', commissioners, 'District 1', { observed: '2026-12-16' }),
  term('James M. Davis', { type: 'sheriff', jurisdiction: hudson }, null, { start: '2026-01-01' }, [], {
    web: 'https://www.hcsonj.org/', email: null, form: 'https://www.hcsonj.org/contact-us',
    locations: [
      { label: null, address: null, phone: '(201) 795-6300', fax: null },
      { label: 'Office', address: '257 Cornelison Avenue, Jersey City, NJ 07302', phone: '(201) 915-1300', fax: null },
    ],
    sources: ['https://www.hcsonj.org/'], checked: '2026-12-29', notes: null,
  }),
  term('Gone', commissioners, 'District 2', { start: '2020-01-01', end: '2026-01-01' }),
]
const rows = (csv: string) => csv.replace(/^\uFEFF/, '').split('\r\n')

test('officialsCsv: by office and seat, successors after the holders they replace', () => {
  const csv = officialsCsv(terms, '2026-12-28', '2026-12-28')
  expect(csv.startsWith('\uFEFF')).toBe(true)
  expect(rows(csv)).toEqual([
    'level,office,seat,name,party,role,since,takes_office,leaves,email,phone,address,website,contact_form,page,selection',
    'county,Hudson County Commissioner,District 1,Kenneth Kopacz,D,,,,,,,,,,https://electeds.hccs.dev/people/kenneth-kopacz,elected',
    'county,Hudson County Commissioner,District 5,Anthony L. Romano,D,Chair,,,2027-01-01,,,,,,https://electeds.hccs.dev/people/anthony-l-romano,elected',
    'county,Hudson County Commissioner,District 5,Ron Bautista,D,,,2027-01-01,,,,,,,https://electeds.hccs.dev/people/ron-bautista,elected',
    'county,Hudson County Sheriff,,James M. Davis,D,,2026-01-01,,,,(201) 795-6300,"257 Cornelison Avenue, Jersey City, NJ 07302",'
    + 'https://www.hcsonj.org/,https://www.hcsonj.org/contact-us,https://electeds.hccs.dev/people/james-m-davis,elected',
    'federal,U.S. Senator from New Jersey,,Andy Kim,D,,2024-12-09,,,,,,,,https://electeds.hccs.dev/people/andy-kim,elected',
    '',
  ])
})

test('officialsCsv: from January 1, only the new board; on a past date, only who was in office then', () => {
  const names = (at: string) => rows(officialsCsv(terms, at, '2026-12-28')).slice(1, -1).map(r => r.split(',')[3])
  expect(names('2027-01-01')).toEqual(['Kenneth Kopacz', 'Ron Bautista', 'James M. Davis', 'Andy Kim'])
  expect(names('2025-06-01')).toEqual(['Gone', 'Andy Kim'])
})

test('officialsCsv: quotes cells with commas or quotes', () => {
  const odea = term('William "Bill" O\'Dea', commissioners, 'District 2', { start: '2024-01-01' })
  expect(rows(officialsCsv([odea], '2026-12-28', '2026-12-28'))[1]).toBe(
    'county,Hudson County Commissioner,District 2,"William ""Bill"" O\'Dea",D,,2024-01-01,,,,,,,,https://electeds.hccs.dev/people/william-bill-o-dea,elected',
  )
})

test('officialsCsv: appointees, after the elected offices of their level; an acting one as such', () => {
  const appointed = (t: Term, acting = false): Term => ({ ...t, acting, seat: { ...t.seat, selection: 'appointed' } })
  const ag = appointed(term('Jennifer Davenport', { type: 'attorney_general', jurisdiction: nj }, null, { start: '2026-01-20' }))
  const prosecutor = appointed(term('Pat Acting', { type: 'county_prosecutor', jurisdiction: hudson }, null, { start: '2025-03-01' }), true)
  const governor = term('Mikie Sherrill', { type: 'governor', jurisdiction: nj }, null, { start: '2026-01-20' })
  expect(rows(officialsCsv([ag, prosecutor, governor], '2026-12-28', '2026-12-28')).slice(1, -1)).toEqual([
    'county,Hudson County Prosecutor,,Pat Acting,D,,2025-03-01,,,,,,,,https://electeds.hccs.dev/people/pat-acting,acting',
    'state,Governor of New Jersey,,Mikie Sherrill,D,,2026-01-20,,,,,,,,https://electeds.hccs.dev/people/mikie-sherrill,elected',
    'state,Attorney General of New Jersey,,Jennifer Davenport,D,,2026-01-20,,,,,,,,https://electeds.hccs.dev/people/jennifer-davenport,appointed',
  ])
})

test('officialsCsv: a body New Jersey shares with New York is interstate', () => {
  const port: AreaRef = { id: 'nynj-port-district', name: 'Port District', path: 'port-district' }
  const board = term('Kevin J. O\'Toole', { type: 'authority_board', jurisdiction: port }, 'New Jersey', { start: '2025-12-18', since: '2017-07-02' })
  const transit = term('Kiabi D. Carson', { type: 'authority_board', jurisdiction: nj }, 'Public member', { start: '2023-02-08' })
  expect(rows(officialsCsv([board, transit], '2026-12-28', '2026-12-28')).slice(1, -1).map(r => r.split(',').slice(0, 4).join(','))).toEqual([
    'state,authority_board,Public member,Kiabi D. Carson',
    'interstate,authority_board,New Jersey,Kevin J. O\'Toole',
  ])
})
