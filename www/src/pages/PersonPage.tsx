import { useQueryClient } from '@tanstack/react-query'
import { useEffect } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { sameMap } from '../../../src/areas'
import { STATE_DISTRICTS } from '../../../src/kinds'
import { PLATFORMS } from '../../../src/socials'
import { appointment, fmtDate, headline, listed, officeTitle, personParty, roleTitles, sortTerms, status, termDates, today } from '../../../src/terms'
import type { Person, PersonSummary, Status, Term } from '../../../src/types'
import { AreaMap } from '../components/AreaMap'
import { AreaLink, PersonLink } from '../components/Cards'
import { ChangeLog } from '../components/ChangeLog'
import { ContactDetails } from '../components/Contact'
import { Officials } from '../components/Officials'
import { Crumbs, Failed, Loading, Party, Section, useTitle } from '../components/bits'
import { HttpError, personQuery, useArea, useAreas, usePeople, usePerson } from '../lib/api'
import { Points } from '../lib/hover'

const host = (url: string) => new URL(url).hostname.replace(/^www\./, '')

function TermCard({ term }: { term: Term }) {
  const s = status(term)
  const roles = roleTitles(term.roles)
  const appointed = appointment(term)
  return (
    <Points area={term.seat.area_id} className={`term ${s}`}>
      <h3><AreaLink area={term.seat.area}>{term.acting ? `Acting ${term.title}` : term.title}</AreaLink></h3>
      <p>
        {roles.map(r => <span key={r} className="role">{r}</span>)}
        {termDates(term) || `In office as of ${fmtDate(term.observed_on!)}; start date not known yet`}
      </p>
      {appointed.length > 0 && <p className="appointment">{appointed.join('. ')}.</p>}
      {term.notes && <p className="muted">{term.notes}</p>}
      <details>
        <summary>
          {term.basis === 'official' ? 'Checked against official records' : 'From news and reference sources'}
          {' '}({term.sources?.length ?? 0} {term.sources?.length === 1 ? 'source' : 'sources'})
        </summary>
        <ul>{term.sources?.map(url => <li key={url}><a href={url} target="_blank" rel="noreferrer">{host(url)}</a> <span className="muted url">{url}</span></li>)}</ul>
      </details>
    </Points>
  )
}

/** Our cropped copy, with the credit its license asks for. */
function Headshot({ person }: { person: Person }) {
  const { photo_credit, photo_license, photo_license_url, photo_source } = person
  return (
    <figure className="photo">
      <img src={`/photos/${person.id}.jpg`} alt={person.label} />
      <figcaption>
        Photo: <a href={photo_source!} target="_blank" rel="noreferrer">{photo_credit}</a>
        {' '}({photo_license_url ? <a href={photo_license_url} target="_blank" rel="noreferrer">{photo_license}</a> : photo_license}), cropped
      </figcaption>
    </figure>
  )
}

/** Their pages on other sites, from their Wikidata item, and their accounts, by platform ("X: @SenBooker, @CoryBooker"). */
function Elsewhere({ person }: { person: Person }) {
  const links = [
    ['Wikipedia', person.wikipedia_url],
    ['Ballotpedia', person.ballotpedia_url],
  ].filter((l): l is [string, string] => !!l[1])
  const platforms = [...new Set(person.socials.map(s => s.platform))]
  return (
    <>
      {links.length > 0 && (
        <p className="elsewhere">
          Also on {links.map(([name, url], i) => (
            <span key={name}>{i ? ' · ' : ''}<a href={url} target="_blank" rel="noreferrer">{name}</a></span>
          ))}
        </p>
      )}
      {platforms.length > 0 && (
        <ul className="socials">
          {platforms.map(platform => (
            <li key={platform}>
              {PLATFORMS[platform].name}: {person.socials.filter(s => s.platform === platform).map((s, i, all) => (
                <span key={s.handle}>
                  {i ? ', ' : ''}
                  <a href={s.url} target="_blank" rel="noreferrer">{PLATFORMS[platform].show(s.handle) ?? (all.length > 1 ? `channel ${i + 1}` : 'channel')}</a>
                </span>
              ))}
            </li>
          ))}
        </ul>
      )}
    </>
  )
}

/**
 * How to reach them in each office they hold or are about to: their own contact details, then the office's (its clerk).
 * Named by office only if there are several.
 */
function Contacts({ terms }: { terms: Term[] }) {
  const offices = [...new Map(terms.filter(t => listed(t)).map(t => [t.office.id, t])).values()]
    .filter(t => t.contact || t.office.contact)
  if (!offices.length) return null
  return (
    <Section title="Contact">
      {offices.map(t => (
        <div key={t.office.id} className="contacts">
          {offices.length > 1 && <h3>{officeTitle(t.office.type, t.office.name, t.office.jurisdiction.name)}</h3>}
          {t.contact && <ContactDetails contact={t.contact} />}
          {t.office.contact && (
            <>
              <h4>{t.office.name}</h4>
              <ContactDetails contact={t.office.contact} />
            </>
          )}
        </div>
      ))}
    </Section>
  )
}

/** The area their main seat represents, among its siblings. */
function SeatMap({ term }: { term: Term }) {
  const { data: areas } = useAreas()
  const { data: seat } = useArea(term.seat.area_id)
  if (!areas || !seat) return null
  const { area, ancestors } = seat
  const parent = ancestors[ancestors.length - 1] ?? area
  return (
    <AreaMap
      areas={areas.areas.filter(a => sameMap(a, area))}
      frame={parent.id}
      focus={area.id}
      zoom={STATE_DISTRICTS.includes(area.kind)}
    />
  )
}

/** Someone in a list of namesakes, muted if they're out of office, with what they hold (or held, or will). */
function Namesake({ person, lower }: { person: PersonSummary, lower?: boolean }) {
  const title = headline(person.status, person.title, lower)
  return <><PersonLink person={person} className={person.status === 'past' ? 'former' : undefined} /> <Party party={person.party} /> <span className="muted">{lower ? `(${title})` : title}</span></>
}

/** Beside the name of someone out of office, or not in it yet. */
const BADGE: Partial<Record<Status, string>> = { past: 'Former', upcoming: 'Incoming' }

/** Those who go by the name a path spells (`/donald-payne`), where it isn't anyone's page. */
function Namesakes({ slug, missing }: { slug: string, missing: Error }) {
  const { data, error } = usePeople(slug)
  const people = data?.people ?? []
  useTitle(people[0]?.short_name ?? null)
  if (error) return <Failed error={error} what="official" />
  if (!data) return <Loading />
  if (!people.length) return <Failed error={missing} what="official" />
  return (
    <section>
      <h1>{people[0].short_name}</h1>
      <p>{people.length} officials go by this name:</p>
      <ul className="namesakes">
        {people.map(p => (
          <li key={p.id}><Namesake person={p} /></li>
        ))}
      </ul>
    </section>
  )
}

/** Someone's page, at `/<handle>`; their id leads here too. */
export default function PersonPage({ slug }: { slug: string }) {
  const { data, error } = usePerson(slug)
  const client = useQueryClient()
  const navigate = useNavigate()
  const { search, hash } = useLocation()
  const handle = data?.person.handle
  useEffect(() => {
    if (!data || !handle || handle === slug) return
    client.setQueryData(personQuery(handle).queryKey, data)
    navigate(`/${handle}${search}${hash}`, { replace: true })
  }, [client, data, handle, hash, navigate, search, slug])
  useTitle(data?.person.label ?? null)
  if (error) return error instanceof HttpError && error.status === 404 ? <Namesakes slug={slug} missing={error} /> : <Failed error={error} what="official" />
  if (!data) return <Loading />
  const { person, namesakes } = data
  const terms = sortTerms(data.terms)
  const [main] = terms
  const badge = BADGE[status(main)]
  return (
    <>
      <section className="split">
        <div>
          <Crumbs items={[main.office.jurisdiction, ...(main.seat.area_id === main.office.jurisdiction_id ? [] : [main.seat.area])]} />
          <h1>{person.label} <Party party={personParty(terms)} />{badge && <span className={`role ${badge.toLowerCase()}`}>{badge}</span>}</h1>
          {person.label !== person.name && <p className="muted full-name">Full name: {person.name}</p>}
          {namesakes.length > 0 && (
            <p className="muted">
              Not to be confused with {namesakes.map((n, i) => <span key={n.id}>{i > 0 && (i === namesakes.length - 1 ? ' or ' : ', ')}<Namesake person={n} lower /></span>)}.
            </p>
          )}
          {person.photo_url && <Headshot person={person} />}
          {person.notes && <p>{person.notes}</p>}
          <ul className="terms">{terms.map(t => <TermCard key={t.id} term={t} />)}</ul>
          {data.appointees.some(t => listed(t)) && (
            <Section title="Their appointees in office">
              <Officials terms={data.appointees} at={today()} together />
            </Section>
          )}
          <Contacts terms={terms} />
          <Elsewhere person={person} />
        </div>
        <aside><SeatMap term={main} /></aside>
      </section>
      <Section title="Changes to this record"><ChangeLog filter={{ person: person.id }} /></Section>
    </>
  )
}
