/** Everyone an area's page lists, as a spreadsheet: one row per official, by office and seat. */
import { listed, officeRank, officeTitle, roleTitles, status, STATUS_ORDER, today } from './terms'
import type { Term } from './types'

export const SITE = 'https://electeds.hccs.dev'

const COLUMNS = ['level', 'office', 'seat', 'name', 'party', 'role', 'since', 'takes_office', 'leaves', 'page']

/** federal | state | county | municipal: a column to filter on. */
function level(type: string): string {
  if (type.startsWith('us_')) return 'federal'
  if (type.startsWith('state_') || type === 'governor' || type === 'lieutenant_governor') return 'state'
  if (type.startsWith('county_') || type === 'sheriff') return 'county'
  return 'municipal'
}

const cell = (v: string) => /[",\r\n]/.test(v) ? `"${v.replaceAll('"', '""')}"` : v

/**
 * Those in office on `at`, and (looking ahead from today) those about to be, each next to the seat's current holder.
 * Starts with a byte-order mark, so that Excel reads names like Cedeño right.
 */
export function officialsCsv(terms: Term[], at = today(), now = today()): string {
  const byLabel = new Intl.Collator('en', { numeric: true }).compare
  const rows = terms
    .filter(t => listed(t, at, now))
    .sort((a, b) =>
      officeRank(a.office.type) - officeRank(b.office.type)
      || byLabel(a.office.id, b.office.id)
      || byLabel(a.seat.label, b.seat.label)
      || STATUS_ORDER[status(a, at)] - STATUS_ORDER[status(b, at)]
      || byLabel(a.person.name, b.person.name))
    .map(t => {
      const upcoming = status(t, at) === 'upcoming'
      return [
        level(t.office.type),
        officeTitle(t.office.type, t.office.name, t.office.jurisdiction.name),
        t.seat.id === t.office.id ? '' : t.seat.label,
        t.person.name,
        t.party ?? '',
        roleTitles(t.roles, upcoming ? t.start_date! : at).join('; '),
        upcoming ? '' : t.since ?? t.start_date ?? '',
        upcoming ? t.start_date! : '',
        t.end_date ?? '',
        `${SITE}/people/${t.person.id}`,
      ]
    })
  return `\uFEFF${[COLUMNS, ...rows].map(r => r.map(cell).join(',')).join('\r\n')}\r\n`
}
