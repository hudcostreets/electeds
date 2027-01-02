/** Pure helpers over terms, shared by the API, the preview cards and the site. */
import type { Role, Status, Term, Window } from './types'

const NJ_DATE = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/New_York' })  // YYYY-MM-DD

/** Today's date in New Jersey (in UTC, evenings there are already tomorrow). */
export const today = (now = new Date()): string => NJ_DATE.format(now)

/**
 * Windows are half-open, `[start_date, end_date)`. Without a start, a term counts from the day a
 * source confirmed it (`observed_on`), as in the API's `at` filter; before that it's `unconfirmed`.
 */
export function status(w: Window, at = today()): Status {
  if (w.end_date !== null && w.end_date <= at) return 'past'
  if (w.start_date !== null && w.start_date > at) return 'upcoming'
  if (w.start_date === null && (w.observed_on === null || w.observed_on > at)) return 'unconfirmed'
  return 'current'
}

/** Whether a page showing `at` lists a term: in office then, or, from today on, about to be. */
export function listed(w: Window, at = today(), now = today()): boolean {
  const s = status(w, at)
  return s === 'current' || (s === 'upcoming' && at >= now)
}

/** Display order of offices within a jurisdiction; unlisted types go last. */
const OFFICE_ORDER = [
  'county_executive', 'county_commissioner', 'sheriff', 'county_clerk', 'county_surrogate', 'county_register', 'county_prosecutor',
  'mayor', 'municipal_council', 'municipal_commission',
  'governor', 'lieutenant_governor', 'attorney_general', 'state_cabinet', 'authority_board', 'state_senate', 'state_assembly',
  'us_senate', 'us_house',
]

export function officeRank(type: string): number {
  // An authority's chief right after its board (by office id: '34-nj-transit-board', '34-nj-transit-ceo').
  const i = OFFICE_ORDER.indexOf(type === 'authority_executive' ? 'authority_board' : type)
  return i < 0 ? OFFICE_ORDER.length : i
}

/** A seat in Congress, whose `jurisdiction` is the state it represents. */
export const isFederal = (officeType: string): boolean => officeType.startsWith('us_')

/** "Hudson County Commissioner", "Mayor of Hoboken"; unlisted types use the office's own name ("Hudson County Clerk"). */
export function officeTitle(type: string, officeName: string, jurisdiction: string): string {
  switch (type) {
    case 'county_commissioner':
    case 'municipal_commission': return `${jurisdiction} Commissioner`
    case 'county_executive': return `${jurisdiction} Executive`
    case 'sheriff': return `${jurisdiction} Sheriff`
    case 'county_prosecutor': return `${jurisdiction} Prosecutor`
    case 'mayor': return `Mayor of ${jurisdiction}`
    case 'municipal_council': return `${jurisdiction} Council Member`
    case 'governor': return `Governor of ${jurisdiction}`
    case 'lieutenant_governor': return `Lieutenant Governor of ${jurisdiction}`
    case 'attorney_general': return `Attorney General of ${jurisdiction}`
    case 'state_senate': return `${jurisdiction} State Senator`
    case 'state_assembly': return `${jurisdiction} Assembly Member`
    case 'us_senate': return `U.S. Senator from ${jurisdiction}`
    case 'us_house': return `U.S. Representative from ${jurisdiction}`
    default: return officeName
  }
}

/** An office's title plus the seat, when the office has several. */
export function seatTitle(
  office: { id: string, type: string, name: string },
  seat: { id: string, label: string },
  jurisdiction: string,
): string {
  const title = officeTitle(office.type, office.name, jurisdiction)
  return seat.id === office.id ? title : `${title}, ${seat.label}`
}

/** What to call a term's holder: mayors chosen by their own board go by that, not by their seat; acting holders as such. */
export function personTitle(t: Term, at = today()): string {
  if (t.roles.some(r => r.role === 'mayor' && status(r, at) === 'current')) return officeTitle('mayor', t.office.name, t.office.jurisdiction.name)
  return t.acting ? `Acting ${t.title}` : t.title
}

/** Whether voters chose the seat's holders (a vacancy filled by appointment still counts), not an appointing office. */
export const elected = (t: Term): boolean => t.seat.selection === 'elected'

/**
 * How an appointee got their seat, as phrases: "Acting", "Nominated by Phil Murphy (Governor of New Jersey), Dec 9,
 * 2025", "Confirmed by the New Jersey Senate, Feb 24, 2026", "Term expired Mar 1, 2024; serving until a successor takes
 * office", "Ex officio, as Commissioner of Transportation", "Hired by the NJ TRANSIT Board of Directors". None for an
 * elected term.
 */
export function appointment(t: Term, at = today()): string[] {
  const a = t.appointment
  if (!a) return []
  if (t.seat.selection === 'ex_officio' && a.ex_officio) return [`Ex officio, as ${a.ex_officio.name}`]
  if (t.seat.selection === 'hired' && a.by && !t.acting) return [`Hired by the ${a.by.name}`]
  const who = a.appointer ? `${a.appointer.name}${a.by ? ` (${a.by.name})` : ''}` : a.by?.name
  const on = (d: string | null) => d ? `, ${fmtDate(d)}` : ''
  const lines = [
    t.acting && `Acting${who ? `, designated by ${who}${on(t.start_date)}` : ''}`,
    !t.acting && who && `${a.nominated_on ? 'Nominated' : 'Appointed'} by ${who}${on(a.nominated_on)}`,
    !t.acting && a.confirmed_by && (a.confirmed_on ? `Confirmed by the ${a.confirmed_by.name}${on(a.confirmed_on)}` : `Confirmed by the ${a.confirmed_by.name}`),
  ]
  if (a.expires && status(t, at) === 'current') {
    lines.push(a.expires <= at ? `Term expired ${fmtDate(a.expires)}; serving until a successor takes office` : `Term ends ${fmtDate(a.expires)}`)
  }
  return lines.filter((l): l is string => !!l)
}

/**
 * What to call someone, from every office they hold while `at`: "Mayor of Union City and State Senator, District 33".
 * Someone holding none goes by their next or last one.
 */
export function personTitles(terms: Term[], at = today()): string {
  // Ex officio seats go without saying, beside the office that brings them.
  const sorted = sortTerms(terms.some(t => t.seat.selection !== 'ex_officio') ? terms.filter(t => t.seat.selection !== 'ex_officio') : terms, at)
  const now = sorted.filter(t => status(t, at) === 'current')
  const titles = [...new Set((now.length ? now : sorted.slice(0, 1)).map(t => personTitle(t, at)))]
  if (titles.length < 3) return titles.join(' and ')
  // Titles with commas in them ("State Senator, District 33") are a list's items only between semicolons.
  const sep = titles.some(t => t.includes(',')) ? '; ' : ', '
  return `${titles.slice(0, -1).join(sep)}${sep}and ${titles.at(-1)}`
}

/** What a title is, said of someone whose leading term is `status`: "Former …" if it's over, "Incoming …" if it's to come. */
const WHEN: Partial<Record<Status, string>> = { past: 'Former', upcoming: 'Incoming' }

/** A title, as someone whose leading term is `status` holds it: "Former U.S. Representative…"; `lower` mid-sentence. */
export function headline(status: Status, title: string, lower = false): string {
  const when = WHEN[status]
  return when ? `${lower ? when.toLowerCase() : when} ${title}` : title
}

/** `personTitles`, said to be former or incoming where they hold no office now. */
export const personHeadline = (terms: Term[], at = today()): string =>
  headline(status(sortTerms(terms, at)[0], at), personTitles(terms, at))

/** Someone's party: that of their first term (current first) to have one, as town elections are nonpartisan. */
export const personParty = (terms: Term[], at = today()): string | null =>
  sortTerms(terms, at).find(t => t.party)?.party ?? null

const ROLE_TITLES: Record<string, string> = {
  director: 'Director', deputy_director: 'Deputy Director', mayor: 'Mayor', deputy_mayor: 'Deputy Mayor',
}

/** What to call an officer role: its own title ("Chair"), else its normalized role's ("Deputy Director"). */
export const roleTitle = (r: Role): string => r.title ?? (r.role ? ROLE_TITLES[r.role] ?? r.role : '')

/** Titles of the officer roles in effect while `at`: "Chair", "Mayor". */
export function roleTitles(roles: Role[], at = today()): string[] {
  return roles
    .filter(r => status(r, at) === 'current')
    .map(roleTitle)
    .filter(Boolean)
}

export const STATUS_ORDER: Record<Status, number> = { current: 0, upcoming: 1, unconfirmed: 2, past: 3 }

/** Current first, then upcoming, then past (latest first); by office, seat and name within each. */
export function sortTerms(terms: Term[], at = today()): Term[] {
  const byLabel = new Intl.Collator('en', { numeric: true }).compare
  // A mayor heads a council's list, and a board's chair and vice chair head the board's; then a board's seats go in the
  // seeds' order (its statute's, roughly), other offices' singly held seats before shared ones, each by label.
  const board = (t: Term) => t.office.type === 'authority_board'
  const presides = (t: Term) => {
    const roles = t.roles.filter(r => status(r, at) === 'current').map(r => r.role)
    return roles.includes('mayor') || (board(t) && roles.includes('director')) ? 0 : board(t) && roles.includes('deputy_director') ? 1 : 2
  }
  const ended = (t: Term) => status(t, at) === 'past' ? t.end_date! : ''
  return [...terms].sort((a, b) =>
    STATUS_ORDER[status(a, at)] - STATUS_ORDER[status(b, at)]
    || ended(b).localeCompare(ended(a))
    || officeRank(a.office.type) - officeRank(b.office.type)
    || byLabel(a.office.id, b.office.id)
    || presides(a) - presides(b)
    || (board(a) ? a.seat.position - b.seat.position : 0)
    || Number(a.seat.members > 1) - Number(b.seat.members > 1)
    || byLabel(a.seat.label, b.seat.label)
    || byLabel(a.person.name, b.person.name))
}

/** `'2027-01-01'` → "Jan 1, 2027". */
/** A date's year, month and day; a partial one's ("1934", "1934-06", where that's all a source gives) from their first day. */
export function ymd(date: string): [number, number, number] {
  const [y, m = 1, d = 1] = date.split('-').map(Number)
  return [y, m, d]
}

/** "Jun 30, 1934"; a partial date to what's known: "Jun 1934", "1934". */
export function fmtDate(date: string): string {
  const parts = date.split('-').length
  if (parts === 1) return date
  const [y, m, d] = ymd(date)
  const opts: Intl.DateTimeFormatOptions = parts === 2 ? { year: 'numeric', month: 'short' } : { year: 'numeric', month: 'short', day: 'numeric' }
  return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString('en-US', { ...opts, timeZone: 'UTC' })
}

/** How long from `since` to `at`, roughly: "18 yrs", "11 mos", "3 wks", "4 days". */
export function tenure(since: string, at = today()): string {
  const [y0, m0, d0] = ymd(since)
  const [y1, m1, d1] = ymd(at)
  const months = (y1 - y0) * 12 + (m1 - m0) - (d1 < d0 ? 1 : 0)
  const n = (k: number, unit: string) => `${k} ${unit}${k === 1 ? '' : 's'}`
  if (months >= 12) return n(Math.floor(months / 12), 'yr')
  if (months >= 1) return n(months, 'mo')
  const days = Math.round((Date.UTC(y1, m1 - 1, d1) - Date.UTC(y0, m0 - 1, d0)) / 864e5)
  return days >= 7 ? n(Math.floor(days / 7), 'wk') : n(days, 'day')
}

/** "since Jan 1, 2026", "takes office Jan 1, 2027", "until Jan 1, 2027"; '' when no dates are known. */
export function termDates(w: Window & { since?: string | null }, at = today()): string {
  const s = status(w, at)
  if (s === 'past') return `${w.start_date ? `${fmtDate(w.start_date)} – ` : 'until '}${fmtDate(w.end_date!)}`
  const since = w.since ?? w.start_date
  const start = s === 'upcoming' ? `takes office ${fmtDate(w.start_date!)}` : since && `since ${fmtDate(since)}`
  const end = w.end_date && `leaves ${fmtDate(w.end_date)}`
  return [start, end].filter(Boolean).join(', ')
}
