import { Fragment, useMemo } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { stringParam, useUrlState } from 'use-prms'
import { status, today } from '../../../src/terms'
import type { Area, AreaResponse, Overlap, Term } from '../../../src/types'
import { AreaMap, type MapArea } from '../components/AreaMap'
import { ChangeLog } from '../components/ChangeLog'
import { DatePicker } from '../components/DatePicker'
import { groupBy, Officials } from '../components/Officials'
import { Crumbs, Failed, KIND, KIND_PLURAL, Loading, NotFound, Party, Section, useTitle } from '../components/bits'
import { useArea, useAreas, useShapes, YMD_RE } from '../lib/api'

const isMayor = (t: Term, at: string) =>
  t.office.type === 'mayor' || t.roles.some(r => r.role === 'mayor' && status(r, at) === 'current')

/** The name people look for first: a town's mayor, a county's executive, a district's member. */
function lead(terms: Term[], area: Pick<Area, 'id' | 'kind'>, at: string): Term[] {
  const current = terms.filter(t => status(t, at) === 'current')
  if (area.kind === 'muni') return current.filter(t => t.office.jurisdiction_id === area.id && isMayor(t, at))
  if (area.kind === 'county') return current.filter(t => t.office.jurisdiction_id === area.id && t.office.type === 'county_executive')
  return current.filter(t => t.seat.area_id === area.id)
}

/** The map beside an area: its parts, or (if it has none) itself among its siblings. */
function Locator({ data, at }: { data: AreaResponse, at: string }) {
  const { area, ancestors, children, terms } = data
  const { data: areas } = useAreas()
  const { data: shapes } = useShapes()
  const kinds = useMemo(
    () => groupBy(children.filter(c => shapes?.has(c.id)), c => c.kind).map(([k]) => k).sort((a, b) => Number(b === 'muni') - Number(a === 'muni')),
    [children, shapes],
  )
  const [picked, pick] = useUrlState('map', stringParam())
  const kind = picked && kinds.includes(picked) ? picked : kinds[0]
  const mapAreas = useMemo<MapArea[]>(() => {
    const detail = (a: Pick<Area, 'id' | 'kind'>) =>
      lead(terms, a, at).map(t => <div key={t.id}>{t.person.name} <Party party={t.party} /></div>)
    return kind
      ? children.filter(c => c.kind === kind).map(c => ({ ...c, detail: detail(c) }))
      : areas?.areas.filter(a => a.parent_id === area.parent_id && a.kind === area.kind) ?? []
  }, [kind, children, terms, at, areas, area])
  const parent = ancestors[ancestors.length - 1]
  return (
    <div>
      {kinds.length > 1 && (
        <div className="tabs" role="group" aria-label="Show on the map">
          {kinds.map(k => (
            <button key={k} type="button" aria-pressed={k === kind} onClick={() => pick(k === kinds[0] ? undefined : k)}>
              {KIND_PLURAL[k] ?? k}
            </button>
          ))}
        </div>
      )}
      <AreaMap areas={mapAreas} frame={kind ? area.id : parent?.id ?? area.id} focus={kind ? undefined : area.id} />
    </div>
  )
}

/** A share this big is all of the place: two sources never draw a line quite the same. */
const WHOLE = 0.98

/** The towns a district is made of, with the wards it takes in of the towns it splits. */
function Covers({ overlaps }: { overlaps: Overlap[] }) {
  const wards = overlaps.filter(o => o.kind === 'ward').sort((a, b) => a.path.localeCompare(b.path, 'en', { numeric: true }))
  const munis = overlaps.filter(o => o.kind === 'muni').sort((a, b) => a.name.localeCompare(b.name))
  return (
    <Section title="Covers">
      <ul className="places detailed">
        {munis.map(m => {
          const split = m.share < WHOLE ? wards.filter(w => w.path.startsWith(`${m.path}/`)) : []
          return (
            <li key={m.id}>
              <span><Link to={`/${m.path}`}>{m.name}</Link>{m.share < WHOLE && <span className="muted"> (part)</span>}</span>
              {split.length > 0 && (
                <span className="muted">
                  {split.map((w, i) => (
                    <Fragment key={w.id}>
                      {i > 0 && ', '}{w.share < WHOLE && 'part of '}<Link to={`/${w.path}`}>{w.name.replace(`${m.name} `, '')}</Link>
                    </Fragment>
                  ))}
                </span>
              )}
            </li>
          )
        })}
      </ul>
    </Section>
  )
}

function AreaView({ data }: { data: AreaResponse }) {
  const { area, ancestors, children, overlaps, terms } = data
  useTitle(area.name)
  const [atParam, setAt] = useUrlState('at', stringParam())
  const at = atParam && YMD_RE.test(atParam) ? atParam : today()
  const { data: overlapping } = useArea(area.id, 'overlapping')
  // Its own government's officials, or (a ward, a district) those elected from it.
  const own = terms.filter(t => t.office.jurisdiction_id === area.id || t.seat.area_id === area.id)
  const ownIds = new Set(own.map(t => t.id))
  const above = overlapping?.terms.filter(t => !ownIds.has(t.id)) ?? []
  const districts = overlaps.filter(o => o.kind === 'commissioner_district')
  const places = children.filter(c => c.kind === 'county' || c.kind === 'muni')
  return (
    <>
      <section className="split">
        <div>
          <Crumbs items={ancestors} />
          <h1>{area.name}</h1>
          <p className="muted">{KIND[area.kind] ?? area.kind}{area.notes && ` · ${area.notes}`}</p>
          <DatePicker at={at} setAt={setAt} terms={[...own, ...above]} />
          {own.length > 0 || !places.length
            ? <Officials terms={own} at={at} />
            : <p>No {area.kind}wide offices are loaded yet. Pick a place below.</p>}
        </div>
        <Locator data={data} at={at} />
      </section>
      {above.some(t => ['current', 'upcoming'].includes(status(t, at))) && (
        <Section title={`Also representing ${area.name}`}>
          <Officials terms={above} at={at} />
          {districts.length > 1 && (
            <p className="muted">
              {area.name} is split between {districts.length} county commissioner districts. <Link to="/find">Look up an address</Link> to see which one it’s in.
            </p>
          )}
        </Section>
      )}
      {area.kind === 'commissioner_district' && overlaps.length > 0 && <Covers overlaps={overlaps} />}
      {places.length > 0 && (
        <Section title={KIND_PLURAL[places[0].kind]}>
          <ul className="places detailed">
            {places.map(p => (
              <li key={p.id}>
                <Link to={`/${p.path}`}>{p.name}</Link>
                {lead(terms, p, at).map(t => (
                  <span key={t.id} className="muted">
                    {p.kind === 'muni' ? 'Mayor' : 'Executive'} <Link to={`/people/${t.person.id}`}>{t.person.name}</Link> <Party party={t.party} />
                  </span>
                ))}
              </li>
            ))}
          </ul>
        </Section>
      )}
      <Section title="Recent changes here" aside={<Link to={`/changes?area=${area.id}`}>All changes</Link>}>
        <ChangeLog filter={{ area: area.id }} max={5} />
      </Section>
    </>
  )
}

/** `/<area path>`, e.g. `/nj/hudson/jersey-city/ward-e`. */
export default function AreaPage() {
  const path = decodeURIComponent(useLocation().pathname).replace(/^\/+|\/+$/g, '')
  const index = useAreas()
  const id = index.data?.areas.find(a => a.path === path)?.id ?? null
  const { data, error } = useArea(id)
  if (index.error ?? error) return <Failed error={(index.error ?? error)!} what="place" />
  if (index.data && !id) return <NotFound what="place" />
  if (!data) return <Loading />
  return <AreaView key={data.area.id} data={data} />
}
