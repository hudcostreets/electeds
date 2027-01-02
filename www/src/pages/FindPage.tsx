/** `/find?ll=<lat>,<lon>`: everyone who represents a spot, most local first. */
import { useMemo } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { stringParam, useUrlState } from 'use-prms'
import { inUse, sameMap } from '../../../src/areas'
import { isFederal, today } from '../../../src/terms'
import type { Area, PointResponse } from '../../../src/types'
import { AddressForm, type FoundState } from '../components/AddressForm'
import { AreaMap } from '../components/AreaMap'
import { AreaLink } from '../components/Cards'
import { DatePicker } from '../components/DatePicker'
import { Officials } from '../components/Officials'
import { Failed, Loading, Section, useTitle } from '../components/bits'
import { useAreas, usePoint, YMD_RE } from '../lib/api'

const LL_RE = /^(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)$/

/** Rounded, in feet: "about 40 feet", "about 500 feet". */
function feet(m: number): string {
  const ft = m * 3.28084
  const step = ft < 100 ? 10 : 50
  return `about ${Math.max(step, Math.round(ft / step) * step)} feet`
}

/** Lines close enough that the spot could really be on the other side. */
function Nearby({ near, accuracy }: { near: PointResponse['near'], accuracy?: number }) {
  if (!near.length) return null
  return (
    <div className="notice">
      <p>
        {accuracy && accuracy > 30
          ? `Your device’s location is only good to ${feet(accuracy)}, and these are within that. If you’re in one of them, someone else represents you:`
          : 'This spot is close to a line. If you’re really on the other side, someone else represents you:'}
      </p>
      <ul>
        {near.map(({ area, meters }) => (
          <li key={area.id}><AreaLink area={area} />, {feet(meters)} away</li>
        ))}
      </ul>
    </div>
  )
}

/** Where the spot is, among its town's wards (or its county's districts). */
function Pinned({ areas, at }: { areas: Area[], at: string }) {
  const { data } = useAreas()
  const ward = areas.find(a => a.kind === 'ward')
  const focus = ward ?? areas.find(a => a.kind === 'muni') ?? areas.find(a => a.kind === 'commissioner_district') ?? areas.find(a => a.kind === 'county')
  const siblings = useMemo(
    () => data?.areas.filter(a => focus && sameMap(a, focus) && inUse(a, at)) ?? [],
    [data, focus, at],
  )
  const [ll] = useUrlState('ll', stringParam())
  const [, lat, lon] = LL_RE.exec(ll ?? '') ?? []
  if (!focus?.parent_id) return null
  return <AreaMap areas={siblings} frame={focus.parent_id} focus={focus.id} pin={{ lat: Number(lat), lon: Number(lon) }} />
}

/** Most local first, for a spot outside New Jersey. */
const OUTSIDE_ORDER = ['transportation_district', 'port_district', 'state', 'states']

/**
 * A spot in no New Jersey county. In New York, parts of it are areas here (the MTA's district, the Port District, the
 * state), so it shows the officials we have for those.
 */
function Outside({ areas, terms, at, label }: { areas: Area[], terms: PointResponse['terms'], at: string, label?: string }) {
  const state = areas.find(a => a.kind === 'state')
  const bodies = areas
    .map(area => ({ area, terms: terms.filter(t => t.office.jurisdiction_id === area.id) }))
    .filter(b => b.terms.length > 0)
    .sort((a, b) => OUTSIDE_ORDER.indexOf(a.area.kind) - OUTSIDE_ORDER.indexOf(b.area.kind))
  return (
    <>
      <section>
        <h1>Outside New Jersey</h1>
        {bodies.length
          ? <p>{label ?? 'That spot'} is {state ? `in ${state.name}` : 'outside New Jersey'}. This site covers New Jersey’s officials, and only some of {state ? `${state.name}’s` : 'its neighbors’'}. Here’s who it has for this spot.</p>
          : <p>{label ?? 'That spot'} isn’t in any New Jersey county, so there’s nobody here to show.</p>}
      </section>
      {bodies.map(({ area, terms }) => (
        <Section key={area.id} title={<AreaLink area={area} />}>
          {/* Unfolded: most of these bodies are all appointees. */}
          <Officials terms={terms} at={at} />
        </Section>
      ))}
    </>
  )
}

function Results({ data, label, accuracy }: { data: PointResponse } & FoundState) {
  const [atParam, setAt] = useUrlState('at', stringParam())
  const at = atParam && YMD_RE.test(atParam) ? atParam : today()
  // The spot's districts on that date: earlier maps' too, when it's in the past.
  const areas = data.areas.filter(a => inUse(a, at))
  const near = data.near.filter(n => inUse(n.area, at))
  const { terms } = data
  const county = areas.find(a => a.kind === 'county')
  if (!county) return <Outside areas={areas} terms={terms} at={at} label={label} />
  const place = areas.find(a => a.kind === 'ward') ?? areas.find(a => a.kind === 'muni') ?? county
  // Each government here, most local first, with the parts of it the spot is in. Congress's seats are the state's.
  const governments = areas.filter(a => ['state', 'county', 'muni'].includes(a.kind)).reverse()
    .flatMap(area => {
      const own = terms.filter(t => t.office.jurisdiction_id === area.id)
      const parts = areas.filter(a => a.parent_id === area.id && !['county', 'muni'].includes(a.kind))
      const congress = parts.filter(a => a.kind === 'congressional_district')
      return [
        { name: area.name, area, districts: parts.filter(a => !congress.includes(a)), terms: own.filter(t => !isFederal(t.office.type)) },
        { name: 'U.S. Congress', area, districts: congress, terms: own.filter(t => isFederal(t.office.type)) },
      ]
    })
    .filter(g => g.terms.length > 0)
  return (
    <>
      <section className="split">
        <div>
          <h1>{label ?? `${data.lat}, ${data.lon}`}</h1>
          <p className="muted">In <AreaLink area={place} />{place.kind !== 'county' && <>, {county.name}</>}</p>
          <DatePicker at={at} setAt={setAt} terms={terms} />
          <Nearby near={near} accuracy={accuracy} />
          {!areas.some(a => a.kind === 'muni') && (
            <p className="notice">Town officials aren’t shown: we don’t have {county.name}’s town governments yet, just Hudson County’s.</p>
          )}
        </div>
        <aside><Pinned areas={areas} at={at} /></aside>
      </section>
      {governments.map(({ name, area, districts, terms }) => (
        <Section
          key={name}
          title={<Link to={`/${area.path}`}>{name}</Link>}
          aside={<span>{districts.map(d => <AreaLink key={d.id} area={d}>{d.name.replace(`${area.name} `, '')}</AreaLink>)}</span>}
        >
          <Officials terms={terms} at={at} fold />
        </Section>
      ))}
    </>
  )
}

export default function FindPage() {
  useTitle('Who represents you')
  const [ll] = useUrlState('ll', stringParam())
  const { state } = useLocation() as { state: FoundState | null }
  const [, lat, lon] = LL_RE.exec(ll ?? '') ?? []
  const { data, error } = usePoint(lat && lon ? { lat, lon, margin: state?.accuracy } : null)
  return (
    <>
      <section>
        {!lat && <h1>Who represents you</h1>}
        {!lat && <p className="lede">Enter an address in New Jersey to see the officials elected to represent it, from town council to Congress.</p>}
        <AddressForm key={ll} />
        {!lat && <p className="muted">Addresses are looked up with the State of New Jersey’s address finder.</p>}
      </section>
      {error ? <Failed error={error} what="spot" /> : data ? <Results data={data} {...state} /> : lat && <Loading />}
    </>
  )
}
