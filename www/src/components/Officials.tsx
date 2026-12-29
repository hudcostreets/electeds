/** An area's officials, by office and seat, on a given date. */
import { fmtDate, listed, sortTerms, status, tenure } from '../../../src/terms'
import type { Role } from '../../../src/types'
import type { Term } from '../../../src/types'
import { groupBy } from '../lib/group'
import { Points } from '../lib/hover'
import { Party } from './bits'
import { Tooltip } from 'tk-tooltip'
import { AreaLink, PersonLink } from './Cards'

/** "18 yrs", with the date it counts from (and the officer roles' dates, if known) in its tip. */
export function Tenure({ term, at }: { term: Term, at: string }) {
  const since = term.since ?? term.start_date!
  const roles = term.roles.filter(r => r.start_date && status(r, at) === 'current')
  return (
    <Tooltip
      content={(
        <>
          <div>{term.title} since {fmtDate(since)}</div>
          {roles.map(r => <div key={r.title ?? r.role}>{r.title ?? r.role} since {fmtDate(r.start_date!)}</div>)}
        </>
      )}
    >
      <span className="tenure" tabIndex={0}>{tenure(since, at)}</span>
    </Tooltip>
  )
}

/** An officer role ("Chair"), with when it began in its tip, if known. */
export function RoleBadge({ role }: { role: Role }) {
  const title = role.title ?? role.role
  const badge = <span className="role">{title}</span>
  return role.start_date ? <Tooltip content={`${title} since ${fmtDate(role.start_date)}`}>{badge}</Tooltip> : badge
}

export function Dates({ term, at }: { term: Term, at: string }) {
  if (status(term, at) === 'upcoming') return <span className="dates soon">takes office {fmtDate(term.start_date!)}</span>
  return (
    <span className="dates">
      {term.since || term.start_date
        ? <Tenure term={term} at={at} />
        : (
          <Tooltip content="In office on this date; we don’t have the start of the term yet">
            <span className="muted">confirmed {fmtDate(term.observed_on!)}</span>
          </Tooltip>
        )}
      {term.end_date && <span className="soon leaves">leaves {fmtDate(term.end_date)}</span>}
    </span>
  )
}

function Row({ term, at, seat }: { term: Term, at: string, seat: boolean }) {
  const { person, party, roles, office } = term
  return (
    <Points area={term.seat.area_id} className={status(term, at)}>
      {seat && (
        term.seat.area_id === office.jurisdiction_id
          ? <span className="seat">{term.seat.label}</span>
          : <AreaLink className="seat" area={term.seat.area}>{term.seat.label}</AreaLink>
      )}
      <span className="who">
        <PersonLink person={person} /> <Party party={party} />
        {roles.filter(r => status(r, at) === 'current' && (r.title ?? r.role)).map(r => <RoleBadge key={r.title ?? r.role} role={r} />)}
      </span>
      <Dates term={term} at={at} />
    </Points>
  )
}

/** Each office's current holders at `at`, each seat's incoming ones right after it. */
export function Officials({ terms, at }: { terms: Term[], at: string }) {
  const shown = sortTerms(terms, at).filter(t => listed(t, at))
  const unconfirmed = terms.filter(t => status(t, at) === 'unconfirmed').length
  const offices = groupBy(shown, t => t.office.id).map(([id, ts]) => {
    const multi = ts.some(t => t.seat.id !== id)
    return (
      <div key={id} className="office">
        <h3>{ts[0].office.name}</h3>
        <ul className="officials">
          {groupBy(ts, t => t.seat.id).flatMap(([, seatTerms]) => seatTerms)
            .map(t => <Row key={t.id} term={t} at={at} seat={multi} />)}
        </ul>
      </div>
    )
  })
  return (
    <>
      {offices.length > 0 ? offices : <p className="muted">No officials on record for {fmtDate(at)}.</p>}
      {unconfirmed > 0 && (
        <p className="muted">
          Not shown: {unconfirmed} {unconfirmed === 1 ? 'official' : 'officials'} who may have been in office on {fmtDate(at)}, but whose start date we don’t have.
        </p>
      )}
    </>
  )
}
