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
    start_date: dates.start ?? null, end_date: dates.end ?? null, observed_on: dates.observed ?? null, since: dates.since ?? dates.start ?? null,
    office: {
      id: officeId, type: office.type, name: office.type, jurisdiction_id: office.jurisdiction.id, jurisdiction: office.jurisdiction, contact: null,
    },
    contact,
    seat: {
      id: seat ? `${officeId}-${seat}` : officeId, label: seat ?? office.jurisdiction.name, members: 1,
      area_id: office.jurisdiction.id, area: office.jurisdiction,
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
    'level,office,seat,name,party,role,since,takes_office,leaves,email,phone,address,website,contact_form,page',
    'county,Hudson County Commissioner,District 1,Kenneth Kopacz,D,,,,,,,,,,https://electeds.hccs.dev/people/kenneth-kopacz',
    'county,Hudson County Commissioner,District 5,Anthony L. Romano,D,Chair,,,2027-01-01,,,,,,https://electeds.hccs.dev/people/anthony-l-romano',
    'county,Hudson County Commissioner,District 5,Ron Bautista,D,,,2027-01-01,,,,,,,https://electeds.hccs.dev/people/ron-bautista',
    'county,Hudson County Sheriff,,James M. Davis,D,,2026-01-01,,,,(201) 795-6300,"257 Cornelison Avenue, Jersey City, NJ 07302",'
    + 'https://www.hcsonj.org/,https://www.hcsonj.org/contact-us,https://electeds.hccs.dev/people/james-m-davis',
    'federal,U.S. Senator from New Jersey,,Andy Kim,D,,2024-12-09,,,,,,,,https://electeds.hccs.dev/people/andy-kim',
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
    'county,Hudson County Commissioner,District 2,"William ""Bill"" O\'Dea",D,,2024-01-01,,,,,,,,https://electeds.hccs.dev/people/william-bill-o-dea',
  )
})
