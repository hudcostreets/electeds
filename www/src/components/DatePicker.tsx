/** The date officials are shown for, with shortcuts to the next changeovers. */
import type { ReactNode } from 'react'
import { fmtDate, today } from '../../../src/terms'
import type { Term } from '../../../src/types'

/** Upcoming dates when someone here takes or leaves office. */
function nextDates(terms: Term[]): string[] {
  const now = today()
  return [...new Set(terms.flatMap(t => [t.start_date, t.end_date]).filter((d): d is string => !!d && d > now))].sort()
}

export function DatePicker({ at, setAt, terms, extra }: {
  at: string
  setAt: (at: string | undefined) => void
  terms: Term[]
  /** After the buttons, e.g. a download link. */
  extra?: ReactNode
}) {
  return (
    <div className="controls">
      <label>
        On{' '}
        <input type="date" value={at} onChange={e => setAt(e.target.value === today() ? undefined : e.target.value || undefined)} />
      </label>
      {at !== today() && <button type="button" onClick={() => setAt(undefined)}>Today</button>}
      {nextDates(terms).filter(d => d !== at).slice(0, 2).map(d => (
        <button key={d} type="button" onClick={() => setAt(d)}>{fmtDate(d)}</button>
      ))}
      {extra}
    </div>
  )
}
