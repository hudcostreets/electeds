/**
 * Cards over links, as GitHub's over its user and repo links: who someone is, or where a place is and who represents
 * it. Each fetches what it shows as the pointer settles on the link, the same query the page it links to makes. A tap
 * follows the link and opens no card, so a card says nothing that page doesn't.
 */
import { useQueryClient } from '@tanstack/react-query'
import { Fragment, useMemo, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { HoverCard } from 'tk-tooltip'
import { inUse, sameMap } from '../../../src/areas'
import { DISTRICTS, KIND } from '../../../src/kinds'
import { around, bounds, pathD, projector } from '../../../src/og/shapes'
import { PLATFORMS, type Social } from '../../../src/socials'
import { elected, fmtDate, listed, personTitle, roleTitle, sortTerms, status, tenure, termDates } from '../../../src/terms'
import type { AreaRef, AreaResponse, Overlap, PersonRef, Term } from '../../../src/types'
import { areaQuery, personQuery, useArea, useAreas, usePerson, useShapes } from '../lib/api'
import { groupBy } from '../lib/group'
import { Party } from './bits'
import { ContactLine } from './Contact'

/** What a link to someone knows of them; the card fetches the rest. */
type Who = Pick<PersonRef, 'id' | 'name' | 'handle' | 'label'> & Partial<PersonRef>

/** Their page's path. */
export const personPath = (person: Pick<PersonRef, 'handle'>) => `/${person.handle}`

export function PersonLink({ person, className, children }: { person: Who, className?: string, children?: ReactNode }) {
  const client = useQueryClient()
  return (
    <HoverCard
      content={() => <PersonCard person={person} />}
      onIntent={() => void client.prefetchQuery(personQuery(person.id))}
      cardProps={{ 'aria-label': person.label }}
    >
      <Link className={className} to={personPath(person)}>{children ?? person.label}</Link>
    </HoverCard>
  )
}

export function AreaLink({ area, className, children }: { area: AreaRef, className?: string, children?: ReactNode }) {
  const client = useQueryClient()
  return (
    <HoverCard
      content={() => <AreaCard area={area} />}
      onIntent={() => void client.prefetchQuery(areaQuery(area.id))}
      cardProps={{ 'aria-label': area.name }}
    >
      <Link className={className} to={`/${area.path}`}>{children ?? area.name}</Link>
    </HoverCard>
  )
}

const mayorRole = (t: Term) => t.roles.find(r => r.role === 'mayor' && status(r) === 'current')

/** "18 yrs, since Jan 8, 2008", "takes office Jan 1, 2027", "Jan 1, 2020 – Jan 1, 2024". A board's mayor: as mayor. */
function when(t: Term): string {
  const since = mayorRole(t)?.start_date ?? t.since ?? t.start_date
  if (status(t) !== 'current' || !since) {
    return termDates(t) || `in office; start date not confirmed (checked ${fmtDate(t.observed_on!)})`
  }
  return [`${tenure(since)}, since ${fmtDate(since)}`, t.end_date && `leaves ${fmtDate(t.end_date)}`].filter(Boolean).join('; ')
}

function TermLine({ term }: { term: Term }) {
  // A board's mayor is titled so (`personTitle`), and dated so (`when`).
  const mayor = mayorRole(term)
  const roles = term.roles.filter(r => r !== mayor && status(r) === 'current' && roleTitle(r))
  return (
    <div className="term">
      <div>{personTitle(term)}</div>
      <div className="muted">{when(term)}</div>
      {roles.map(r => (
        <div key={roleTitle(r)} className="muted">
          <span className="role">{roleTitle(r)}</span>{r.start_date && ` since ${fmtDate(r.start_date)}`}
        </div>
      ))}
    </div>
  )
}

/** Their pages on other sites, then the first of their accounts on each platform. */
function Elsewhere({ person, socials = [] }: { person: Who, socials?: Social[] }) {
  const first = socials.filter((s, i) => socials.findIndex(o => o.platform === s.platform) === i)
  const links = [['Wikipedia', person.wikipedia_url], ['Ballotpedia', person.ballotpedia_url], ...first.map(s => [PLATFORMS[s.platform].name, s.url])]
    .filter((l): l is [string, string] => !!l[1])
  if (!links.length) return null
  return (
    <div className="elsewhere">
      {links.map(([name, url], i) => <Fragment key={name}>{i > 0 && ' · '}<a href={url} target="_blank" rel="noreferrer">{name}</a></Fragment>)}
    </div>
  )
}

/** Their photo, what they hold now (or will, or last did), and their pages elsewhere. */
function PersonCard({ person: ref }: { person: Who }) {
  const { data, error } = usePerson(ref.id)
  const person: Who = data?.person ?? ref
  const terms = data && sortTerms(data.terms)
  const now = terms?.filter(t => status(t) === 'current' || status(t) === 'upcoming')
  const shown = now?.length ? now : terms?.slice(0, 1)
  const earlier = terms && shown ? terms.length - shown.length : 0
  // How to reach them in their first office that says.
  const reach = now?.find(t => t.contact)?.contact
  return (
    <div className="person-card">
      {person.headshot_url && <img className="headshot" src={`/photos/${person.id}.jpg`} alt="" width={64} height={80} />}
      <div>
        <div className="name"><Link to={personPath(person)}>{person.label}</Link> <Party party={terms?.[0]?.party ?? null} /></div>
        {error
          ? <p className="error">Couldn’t load this: {error.message}</p>
          : shown
            ? shown.map(t => <TermLine key={t.id} term={t} />)
            : <p className="muted">Loading…</p>}
        {reach && <ContactLine contact={reach} />}
        {earlier > 0 && <div className="muted more">and {earlier} earlier {earlier === 1 ? 'term' : 'terms'}</div>}
        <Elsewhere person={person} socials={data?.person.socials} />
      </div>
    </div>
  )
}

/** Short names for offices in a list of who holds them. */
const HOLDS: Record<string, string> = {
  governor: 'Governor',
  lieutenant_governor: 'Lt. Governor',
  us_senate: 'U.S. Senate',
  us_house: 'U.S. House',
  state_senate: 'Senate',
  state_assembly: 'Assembly',
  county_executive: 'Executive',
  county_commissioner: 'Commissioners',
  sheriff: 'Sheriff',
  county_clerk: 'Clerk',
  county_surrogate: 'Surrogate',
  county_register: 'Register',
  mayor: 'Mayor',
  municipal_council: 'Council',
  municipal_commission: 'Commissioners',
}

/**
 * Who holds elected office there, and who's about to: a town's or county's own government (its wards' seats too), else
 * the seats that represent just this area (a district's members; the state's Governor and senators, not the Legislature).
 */
function holders({ area, terms }: AreaResponse): [string, Term[]][] {
  const own = ['muni', 'county'].includes(area.kind)
  const shown = sortTerms(terms).filter(t =>
    listed(t) && elected(t) && (own ? t.office.jurisdiction_id === area.id : t.seat.area_id === area.id))
  return groupBy(shown, t => mayorRole(t) ? 'Mayor' : HOLDS[t.office.type] ?? t.office.name)
}

/** Within a county or the state: "Legislative District 29". */
const short = (name: string) => name.replace(/^(New Jersey|.+ County) (?=.*District)/, '')

/** A share of an overlap less than all of it; see `isPart` on the area page. */
const part = (o: Overlap) => o.share < (o.kind === 'county' ? 0.9999 : 0.98)

/** A district's counties and towns, or a place's districts (on today's maps). */
function Overlaps({ data }: { data: AreaResponse }) {
  const current = data.overlaps.filter(o => inUse(o))
  const name = (o: Overlap) => `${short(o.name)}${part(o) ? ' (part)' : ''}`
  const rows: [string, Overlap[]][] = DISTRICTS.includes(data.area.kind)
    ? [['Counties', current.filter(o => o.kind === 'county')], ['Towns', current.filter(o => o.kind === 'muni')]]
    : [['Districts', current.filter(o => DISTRICTS.includes(o.kind))]]
  const shown = rows.filter(([, os]) => os.length)
  if (!shown.length) return null
  return (
    <dl className="holders">
      {shown.map(([label, os]) => (
        <Fragment key={label}>
          <dt className="muted">{label}</dt>
          <dd>{os.map((o, i) => <Fragment key={o.id}>{i > 0 && ', '}<Link to={`/${o.path}`}>{name(o)}</Link></Fragment>)}</dd>
        </Fragment>
      ))}
    </dl>
  )
}

/** Where it is, who represents it, and what it overlaps. */
function AreaCard({ area: ref }: { area: AreaRef }) {
  const { data, error } = useArea(ref.id)
  const { data: index } = useAreas()
  const area = data?.area
  const parent = area?.parent_id ? index?.areas.find(a => a.id === area.parent_id) : undefined
  const who = data && holders(data)
  return (
    <div className="area-card">
      <div className="name"><Link to={`/${ref.path}`}>{ref.name}</Link></div>
      {area && <div className="muted">{KIND[area.kind] ?? area.kind}{parent && ` in ${parent.name}`}</div>}
      <MiniMap id={ref.id} />
      {error
        ? <p className="error">Couldn’t load this: {error.message}</p>
        : !data
          ? <p className="muted">Loading…</p>
          : (
            <>
              {who && who.length > 0 && (
                <dl className="holders">
                  {who.map(([office, ts]) => (
                    <Fragment key={office}>
                      <dt className="muted">{office}</dt>
                      <dd>
                        {ts.map((t, i) => (
                          <Fragment key={t.id}>
                            {i > 0 && ', '}<Link to={personPath(t.person)}>{t.person.label}</Link>
                            {status(t) === 'upcoming' && <span className="soon"> from {fmtDate(t.start_date!)}</span>}
                            {status(t) === 'current' && t.end_date && <span className="soon"> until {fmtDate(t.end_date)}</span>}
                          </Fragment>
                        ))}
                      </dd>
                    </Fragment>
                  ))}
                </dl>
              )}
              <Overlaps data={data} />
            </>
          )}
    </div>
  )
}

const W = 320
const H = 180
const BOX = { x: 4, y: 4, w: W - 8, h: H - 8 }

/** The area, filled, among the outlines of its siblings within its parent; zoomed in if it's small there. */
function MiniMap({ id }: { id: string }) {
  const { data: index } = useAreas()
  const area = index?.areas.find(a => a.id === id)
  const { data: shapes } = useShapes(!!area?.end_date)
  const drawn = useMemo(() => {
    const own = shapes?.get(id)
    if (!index || !area || !shapes || !own) return null
    const frame = (area.parent_id && shapes.get(area.parent_id)) || own
    const whole = bounds(frame)
    const project = projector(around(bounds(own), whole, 0.4, BOX), BOX)
    return {
      frame: frame === own ? null : pathD(frame, project),
      siblings: index.areas.filter(a => a.id !== id && sameMap(a, area)).flatMap(a => {
        const s = shapes.get(a.id)
        return s ? [pathD(s, project)] : []
      }),
      own: pathD(own, project),
    }
  }, [id, index, area, shapes])
  if (!drawn) return <div className="mini-map" />
  return (
    <svg className="mini-map" viewBox={`0 0 ${W} ${H}`} aria-hidden="true">
      {drawn.siblings.map((d, i) => <path key={i} className="sibling" d={d} />)}
      {drawn.frame && <path className="frame" d={drawn.frame} />}
      <path className="own" d={drawn.own} />
    </svg>
  )
}
