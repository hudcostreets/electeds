/** Everyone an area's page lists, in one table, as its CSV has them: searchable, by level, sortable. */
import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { stringParam, useUrlState } from 'use-prms'
import { LEVELS, officialRows, type Level, type OfficialRow } from '../../../src/csv'
import { status } from '../../../src/terms'
import type { Term } from '../../../src/types'
import { Points } from '../lib/hover'
import { Party } from './bits'
import { Dates, RoleBadge } from './Officials'

type SortKey = 'office' | 'name' | 'since'
const LABELS: Record<SortKey, string> = { office: 'Office', name: 'Name', since: 'In office' }

/** Lower case, without accents: "Cedeño" matches "cedeno". */
const fold = (s: string) => s.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase()

/** "Teresa Ruiz" → "Ruiz", "Donald M. Payne Jr." → "Payne". */
const surname = (name: string) => name.replace(/,? (Jr|Sr|II|III|IV)\.?$/, '').split(' ').at(-1)!

const byLabel = new Intl.Collator('en', { numeric: true }).compare

/** Longest-serving first; those about to take office, and those with no start date, last. */
const sinceKey = (r: OfficialRow) => r.since || (r.takes_office ? `~${r.takes_office}` : '~~')

export function OfficialsTable({ terms, at }: { terms: Term[], at: string }) {
  const [q, setQ] = useUrlState('q', stringParam())
  const [lvl, setLvl] = useUrlState('level', stringParam())
  const [sort, setSort] = useState<{ key: SortKey, desc: boolean }>({ key: 'office', desc: false })
  const rows = useMemo(() => officialRows(terms, at), [terms, at])
  const levels = new Set((lvl ?? '').split(',').filter((l): l is Level => LEVELS.includes(l as Level)))
  const counts = Object.fromEntries(LEVELS.map(l => [l, rows.filter(r => r.level === l).length]))
  const words = fold(q ?? '').split(/\s+/).filter(Boolean)
  const shown = useMemo(() => {
    const matching = rows.filter(r =>
      (!levels.size || levels.has(r.level))
      && words.every(w => fold([r.office, r.seat, r.name, r.party, r.role, r.term.office.jurisdiction.name].join(' ')).includes(w)))
    const order = new Map(rows.map((r, i) => [r, i]))
    const cmp = {
      office: (a: OfficialRow, b: OfficialRow) => order.get(a)! - order.get(b)!,
      name: (a: OfficialRow, b: OfficialRow) => byLabel(surname(a.name), surname(b.name)) || byLabel(a.name, b.name),
      since: (a: OfficialRow, b: OfficialRow) => sinceKey(a).localeCompare(sinceKey(b)) || order.get(a)! - order.get(b)!,
    }[sort.key]
    return matching.sort((a, b) => sort.desc ? cmp(b, a) : cmp(a, b))
  }, [rows, lvl, q, sort])  // eslint-disable-line react-hooks/exhaustive-deps
  const toggle = (l: Level) => {
    const next = new Set(levels)
    if (next.has(l)) next.delete(l)
    else next.add(l)
    setLvl(next.size && next.size < LEVELS.length ? LEVELS.filter(x => next.has(x)).join(',') : undefined)
  }
  const head = (key: SortKey, className?: string) => (
    <th className={className} aria-sort={sort.key === key ? (sort.desc ? 'descending' : 'ascending') : undefined}>
      <button type="button" onClick={() => setSort(s => ({ key, desc: s.key === key && !s.desc }))}>
        {LABELS[key]}{sort.key === key && (sort.desc ? ' ▾' : ' ▴')}
      </button>
    </th>
  )
  return (
    <div className="officials-table">
      <div className="table-tools">
        <input
          type="search"
          placeholder="Name, office, town…"
          aria-label="Search officials"
          value={q ?? ''}
          onChange={e => setQ(e.target.value || undefined)}
        />
        <div className="tabs" role="group" aria-label="Levels of government">
          {LEVELS.filter(l => counts[l]).map(l => (
            <button key={l} type="button" aria-pressed={levels.has(l)} onClick={() => toggle(l)}>
              {l[0].toUpperCase() + l.slice(1)} <span className="muted">{counts[l]}</span>
            </button>
          ))}
        </div>
        <span className="muted count">{shown.length === rows.length ? `${rows.length} officials` : `${shown.length} of ${rows.length}`}</span>
      </div>
      <table>
        <thead>
          <tr>{head('office')}{head('name')}{head('since', 'when')}</tr>
        </thead>
        <tbody>
          {shown.map(({ term: t, office, seat }) => (
            <Points key={t.id} as="tr" area={t.seat.area_id} className={status(t, at)}>
              <td>
                {office}
                {seat && <Link className="seat" to={`/${t.seat.area.path}`}>{seat}</Link>}
              </td>
              <td className="who">
                <Link to={`/people/${t.person.id}`}>{t.person.name}</Link> <Party party={t.party} />
                {t.roles.filter(r => status(r, t.start_date && t.start_date > at ? t.start_date : at) === 'current' && (r.title ?? r.role))
                  .map(r => <RoleBadge key={r.title ?? r.role} role={r} />)}
              </td>
              <td className="when"><Dates term={t} at={at} /></td>
            </Points>
          ))}
        </tbody>
      </table>
      {shown.length === 0 && <p className="muted">No one here matches.</p>}
    </div>
  )
}
