/** The changelog: commits to the seed files, each expandable into what it changed. */
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { fmtDate, termDates } from '../../../src/terms'
import type { Change, CommitsResponse } from '../../../src/types'
import { useCommitChanges, useCommits, type ChangeFilter } from '../lib/api'
import { ENTITY_PLURAL, fieldChanges, summarize, tidy, total } from '../lib/changes'
import { Failed, Loading, Party } from './bits'
import { groupBy } from './Officials'

const str = (v: unknown) => typeof v === 'string' ? v : null

function Detail({ change: c }: { change: Change }) {
  if (c.op === 'changed') return <ul className="fields">{fieldChanges(c.fields).map(f => <li key={f}>{f}</li>)}</ul>
  if (c.entity !== 'term') return null
  const { start_date, end_date, observed_on, party } = c.fields
  return (
    <>
      {' '}<Party party={str(party)} />
      {' '}<span className="muted">{termDates({ start_date: str(start_date), end_date: str(end_date), observed_on: str(observed_on) })}</span>
    </>
  )
}

function Entry({ change: c }: { change: Change }) {
  const person = c.person_id && (c.person ? <Link to={`/people/${c.person.id}`}>{c.person.name}</Link> : c.person_id)
  const name = str(c.fields.name) ?? c.key
  const area = c.area ? <Link to={`/${c.area.path}`}>{c.area.name}</Link> : c.area_id
  const role = c.entity === 'role' && (str(c.fields.title) ?? c.key.split('/')[2])
  return (
    <li data-op={c.op}>
      {c.entity === 'term' && <>{person}, {c.title ?? c.key}</>}
      {c.entity === 'role' && <>{person}, {role} <span className="muted">({c.title ?? c.key})</span></>}
      {c.entity === 'person' && (person || name)}
      {c.entity === 'area' && (c.area ? area : name)}
      {(c.entity === 'office' || c.entity === 'seat') && <>{c.title ?? name} <span className="muted">in {area}</span></>}
      <Detail change={c} />
    </li>
  )
}

function Changes({ sha, filter }: { sha: string, filter: ChangeFilter }) {
  const { data, error, hasNextPage, fetchNextPage, isFetchingNextPage } = useCommitChanges(sha, filter, true)
  if (error) return <Failed error={error} what="change" />
  if (!data) return <Loading />
  const changes = tidy(data.pages.flatMap(p => p.changes))
  return (
    <>
      {groupBy(changes, c => c.entity).map(([entity, cs]) => (
        <div key={entity} className="entity">
          <h4>{ENTITY_PLURAL[entity]}</h4>
          <ul className="changes">{cs.map(c => <Entry key={c.id} change={c} />)}</ul>
        </div>
      ))}
      {hasNextPage && (
        <button type="button" onClick={() => fetchNextPage()} disabled={isFetchingNextPage}>Show more</button>
      )}
    </>
  )
}

/** Commits this small start out expanded. */
const SMALL = 25

function Commit({ commit, filter }: { commit: CommitsResponse['commits'][number], filter: ChangeFilter }) {
  const [open, setOpen] = useState(total(commit.counts) <= SMALL)
  return (
    <li className="commit">
      <div>
        <time dateTime={commit.date}>{fmtDate(commit.date.slice(0, 10))}</time>
        {' '}<a href={commit.url} target="_blank" rel="noreferrer">{commit.subject.replaceAll('`', '')}</a>
      </div>
      <button type="button" className="summary" aria-expanded={open} onClick={() => setOpen(!open)}>
        {summarize(commit.counts)}
      </button>
      {open && <Changes sha={commit.sha} filter={filter} />}
    </li>
  )
}

export function ChangeLog({ filter = {}, max }: { filter?: ChangeFilter, max?: number }) {
  const { data, error } = useCommits(filter)
  if (error) return <Failed error={error} what="changelog" />
  if (!data) return <Loading />
  if (!data.commits.length) return <p className="muted">No changes on record.</p>
  return (
    <ul className="commits">
      {data.commits.slice(0, max).map(c => <Commit key={`${c.sha}:${JSON.stringify(filter)}`} commit={c} filter={filter} />)}
    </ul>
  )
}
