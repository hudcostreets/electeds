/**
 * Everyone an area's page lists, as its CSV has them: a column per CSV column, searchable, by level, sortable by any
 * column. Names link to their pages (the CSV's `page` column).
 */
import { useMemo, useState } from 'react'
import { stringParam, useUrlState } from 'use-prms'
import { COLUMNS, LEVELS, officialRows, type Level, type OfficialRow } from '../../../src/csv'
import { status } from '../../../src/terms'
import type { Term } from '../../../src/types'
import { Points } from '../lib/hover'
import { AreaLink, PersonLink } from './Cards'
import { Phone } from './Contact'

type Column = Exclude<typeof COLUMNS[number], 'page'>
const SHOWN = COLUMNS.filter((c): c is Column => c !== 'page')
const DATES: Column[] = ['since', 'takes_office', 'leaves']

/** Lower case, without accents: "Cedeño" matches "cedeno". */
const fold = (s: string) => s.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase()

/** "Teresa Ruiz" → "Ruiz", "Donald M. Payne Jr." → "Payne". */
const surname = (name: string) => name.replace(/,? (Jr|Sr|II|III|IV)\.?$/, '').split(' ').at(-1)!

const byLabel = new Intl.Collator('en', { numeric: true }).compare

export function OfficialsTable({ terms, at }: { terms: Term[], at: string }) {
  const [q, setQ] = useUrlState('q', stringParam())
  const [lvl, setLvl] = useUrlState('level', stringParam())
  // `null`: the CSV's own order (by office).
  const [sort, setSort] = useState<{ key: Column, desc: boolean } | null>(null)
  const rows = useMemo(() => officialRows(terms, at), [terms, at])
  const levels = new Set((lvl ?? '').split(',').filter((l): l is Level => LEVELS.includes(l as Level)))
  const counts = Object.fromEntries(LEVELS.map(l => [l, rows.filter(r => r.level === l).length]))
  const words = fold(q ?? '').split(/\s+/).filter(Boolean)
  const shown = useMemo(() => {
    const matching = rows.filter(r =>
      (!levels.size || levels.has(r.level))
      && words.every(w => fold([r.office, r.seat, r.name, r.party, r.role, r.term.office.jurisdiction.name].join(' ')).includes(w)))
    if (!sort) return matching
    const order = new Map(rows.map((r, i) => [r, i]))
    const value = (r: OfficialRow) => sort.key === 'name' ? `${surname(r.name)} ${r.name}` : r[sort.key]
    // Blanks last, whichever way; ties in the CSV's order.
    return matching.sort((a, b) => {
      const [x, y] = [value(a), value(b)]
      if (!x !== !y) return x ? -1 : 1
      return (sort.desc ? byLabel(y, x) : byLabel(x, y)) || order.get(a)! - order.get(b)!
    })
  }, [rows, lvl, q, sort])  // eslint-disable-line react-hooks/exhaustive-deps
  const toggle = (l: Level) => {
    const next = new Set(levels)
    if (next.has(l)) next.delete(l)
    else next.add(l)
    setLvl(next.size && next.size < LEVELS.length ? LEVELS.filter(x => next.has(x)).join(',') : undefined)
  }
  // Ascending, descending, then back to the CSV's order.
  const resort = (key: Column) => setSort(s => s?.key !== key ? { key, desc: false } : s.desc ? null : { key, desc: true })
  const cell = (r: OfficialRow, c: Column) => {
    if (c === 'name') return <PersonLink person={r.term.person}>{r.term.person.name}</PersonLink>  // full names, as the CSV has
    if (c === 'seat' && r.seat) return <AreaLink area={r.term.seat.area}>{r.seat}</AreaLink>
    if (c === 'email' && r.email) return <a href={`mailto:${r.email}`}>{r.email}</a>
    if (c === 'phone' && r.phone) return <Phone phone={r.phone} />
    if ((c === 'website' || c === 'contact_form') && r[c]) return <a href={r[c]} target="_blank" rel="noreferrer">{r[c]}</a>
    return r[c]
  }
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
        <span className="muted count">{shown.length === rows.length ? `${rows.length} rows` : `${shown.length} of ${rows.length} rows`}</span>
      </div>
      <div className="grid" tabIndex={0} aria-label="Officials, as in the CSV">
        <table>
          <thead>
            <tr>
              {SHOWN.map(c => (
                <th key={c} aria-sort={sort?.key === c ? (sort.desc ? 'descending' : 'ascending') : undefined}>
                  <button type="button" onClick={() => resort(c)}>
                    {c}<span className="arrow">{sort?.key === c ? (sort.desc ? '▾' : '▴') : ''}</span>
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {shown.map(r => (
              <Points key={r.term.id} as="tr" area={r.term.seat.area_id} className={status(r.term, at)}>
                {SHOWN.map(c => <td key={c} className={DATES.includes(c) ? `col-${c} date` : `col-${c}`}>{cell(r, c)}</td>)}
              </Points>
            ))}
          </tbody>
        </table>
      </div>
      {shown.length === 0 && <p className="muted">No one here matches.</p>}
    </div>
  )
}
