/** Everyone an area's page lists, one row per official, by office and seat: the site's table, and its CSV. */
import { listed, officeRank, officeTitle, roleTitles, status, STATUS_ORDER, today } from './terms'
import { interstate } from './kinds'
import type { Term } from './types'

export const SITE = 'https://electeds.hccs.dev'

export const LEVELS = ['federal', 'interstate', 'state', 'county', 'municipal'] as const
export type Level = typeof LEVELS[number]

/** An office's level, by its type, or `interstate` for a body New Jersey shares with New York (the Port Authority's). */
export function level(type: string, jurisdiction: string): Level {
  if (type.startsWith('us_')) return 'federal'
  if (interstate(jurisdiction)) return 'interstate'
  if (type.startsWith('state_') || type.startsWith('authority_') || ['governor', 'lieutenant_governor', 'attorney_general'].includes(type)) return 'state'
  if (type.startsWith('county_') || type === 'sheriff') return 'county'
  return 'municipal'
}

export interface OfficialRow {
  level: Level
  /** "Hudson County Commissioner" */
  office: string
  /** "District 5"; '' for an office with one seat. */
  seat: string
  name: string
  party: string
  /** "Chair"; several joined with "; ". */
  role: string
  /** Start of unbroken service in the office, for those in office. */
  since: string
  /** For those about to take office. */
  takes_office: string
  leaves: string
  /** The holder's own contact details: their email, their first phone and address, their page on the government's
   * site, and a contact form. */
  email: string
  phone: string
  address: string
  website: string
  contact_form: string
  page: string
  /** elected | appointed | ex_officio | hired | acting (holding the seat without its regular appointment). */
  selection: string
  term: Term
}

/** Those in office on `at`, and (looking ahead from today) those about to be, each next to the seat's current holder. */
export function officialRows(terms: Term[], at = today(), now = today()): OfficialRow[] {
  const byLabel = new Intl.Collator('en', { numeric: true }).compare
  return terms
    .filter(t => listed(t, at, now))
    .sort((a, b) =>
      officeRank(a.office.type) - officeRank(b.office.type)
      || byLabel(a.office.id, b.office.id)
      || byLabel(a.seat.label, b.seat.label)
      || STATUS_ORDER[status(a, at)] - STATUS_ORDER[status(b, at)]
      || byLabel(a.person.name, b.person.name))
    .map(t => {
      const upcoming = status(t, at) === 'upcoming'
      const c = t.contact
      return {
        level: level(t.office.type, t.office.jurisdiction_id),
        office: officeTitle(t.office.type, t.office.name, t.office.jurisdiction.name),
        seat: t.seat.id === t.office.id ? '' : t.seat.label,
        name: t.person.name,
        party: t.party ?? '',
        role: roleTitles(t.roles, upcoming ? t.start_date! : at).join('; '),
        since: upcoming ? '' : t.since ?? t.start_date ?? '',
        takes_office: upcoming ? t.start_date! : '',
        leaves: t.end_date ?? '',
        email: c?.email ?? '',
        phone: c?.locations.find(l => l.phone)?.phone ?? '',
        address: c?.locations.find(l => l.address)?.address ?? '',
        website: c?.web ?? '',
        contact_form: c?.form ?? '',
        page: `${SITE}/people/${t.person.id}`,
        selection: t.acting ? 'acting' : t.seat.selection,
        term: t,
      }
    })
}

/** The CSV's columns, in order. */
export const COLUMNS = [
  'level', 'office', 'seat', 'name', 'party', 'role', 'since', 'takes_office', 'leaves', 'email', 'phone', 'address', 'website', 'contact_form', 'page', 'selection',
] as const

const cell = (v: string) => /[",\r\n]/.test(v) ? `"${v.replaceAll('"', '""')}"` : v

/** `officialRows` as CSV. Starts with a byte-order mark, so that Excel reads names like Cedeño right. */
export function officialsCsv(terms: Term[], at = today(), now = today()): string {
  const rows = officialRows(terms, at, now).map(r => COLUMNS.map(c => r[c]))
  return `\uFEFF${[COLUMNS, ...rows].map(r => r.map(cell).join(',')).join('\r\n')}\r\n`
}
