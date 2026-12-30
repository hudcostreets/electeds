import { Fragment, useMemo } from 'react'
import { Link } from 'react-router-dom'
import { fmtDate, today } from '../../../src/terms'
import type { Term } from '../../../src/types'
import { AddressForm } from '../components/AddressForm'
import { AreaMap } from '../components/AreaMap'
import { ChangeLog } from '../components/ChangeLog'
import { Failed, Loading, Party, Section, useTitle } from '../components/bits'
import { AreaLink, PersonLink } from '../components/Cards'
import { useAreas, useTurnover } from '../lib/api'
import { groupBy } from '../lib/group'

/** Who's taking office and leaving in the next 90 days, by date and then place. */
function Turnover() {
  const from = today()
  const to = new Date(Date.parse(from) + 90 * 86400e3).toISOString().slice(0, 10)
  const { data, error } = useTurnover(from, to)
  if (error) return <Failed error={error} what="list" />
  if (!data) return <Loading />
  const events = data.terms.flatMap(term => [
    ...(term.start_date && term.start_date >= from && term.start_date < to ? [{ term, date: term.start_date, arrives: true }] : []),
    ...(term.end_date && term.end_date >= from && term.end_date < to ? [{ term, date: term.end_date, arrives: false }] : []),
  ]).sort((a, b) => a.date.localeCompare(b.date))
  if (!events.length) return <p className="muted">Nobody on record is due to take or leave office in the next 90 days.</p>
  const names = (terms: Term[]) => terms.map((t, i) => (
    <Fragment key={t.id}>
      <PersonLink person={t.person} />
      <span className="nowrap"> <Party party={t.party} />{i < terms.length - 1 && ','}</span>{' '}
    </Fragment>
  ))
  return groupBy(events, e => e.date).map(([date, on]) => (
    <div key={date}>
      <h3>{fmtDate(date)}</h3>
      <ul className="turnover">
        {groupBy(on, e => e.term.seat.id)
          .sort(([, a], [, b]) => a[0].term.office.jurisdiction.name.localeCompare(b[0].term.office.jurisdiction.name))
          .map(([seat, es]) => {
            const { term } = es[0]
            const ins = es.filter(e => e.arrives).map(e => e.term)
            // Someone going from a partial term straight into a full one isn't leaving.
            const staying = new Set(ins.map(t => t.person.id))
            const outs = es.filter(e => !e.arrives && !staying.has(e.term.person.id)).map(e => e.term)
            return (
              <li key={seat}>
                <AreaLink className="seat" area={term.seat.area}>{term.title}</AreaLink>
                <span>
                  {ins.length > 0 && names(ins)}
                  {outs.length > 0 && <span className="muted">{ins.length ? 'replacing ' : 'Leaving: '}{names(outs)}</span>}
                </span>
              </li>
            )
          })}
      </ul>
    </div>
  ))
}

export default function Home() {
  useTitle('Who represents New Jersey')
  const { data } = useAreas()
  const counties = useMemo(() => data?.areas.filter(a => a.kind === 'county') ?? [], [data])
  return (
    <>
      <section className="split">
        <div>
          <h1>Who represents New Jersey</h1>
          <p className="lede">
            New Jersey’s elected officials, and the people they appoint: who holds each office, the places they represent, and when that changes. Look up your address, or pick a county.
          </p>
          <AddressForm />
          <ul className="places">
            {counties.map(c => <li key={c.id}><AreaLink area={c}>{c.name.replace(/ County$/, '')}</AreaLink></li>)}
          </ul>
          <p><Link to="/nj">All of New Jersey</Link>: the governor, the Legislature and members of Congress</p>
        </div>
        <AreaMap areas={counties} frame="34" />
      </section>
      <Section title="Taking office soon"><Turnover /></Section>
      <Section title="Recent changes" aside={<Link to="/changes">All changes</Link>}><ChangeLog max={3} /></Section>
    </>
  )
}
