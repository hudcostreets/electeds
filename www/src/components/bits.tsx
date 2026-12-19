/** Small shared pieces. */
import { useEffect, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { HttpError } from '../lib/api'
import { Tooltip } from './Tooltip'

export const KIND: Record<string, string> = {
  state: 'State', county: 'County', muni: 'Municipality', ward: 'Ward', commissioner_district: 'Commissioner district',
}

export const KIND_PLURAL: Record<string, string> = {
  county: 'Counties', muni: 'Towns', ward: 'Wards', commissioner_district: 'Commissioner districts',
}

const PARTY: Record<string, string> = { D: 'Democrat', R: 'Republican', I: 'Independent' }

export function Party({ party }: { party: string | null }) {
  if (!party) return null
  return <Tooltip content={PARTY[party] ?? party}><span className="party" data-party={party}>{party}</span></Tooltip>
}

export function Crumbs({ items }: { items: { path: string, name: string }[] }) {
  return (
    <nav className="crumbs" aria-label="Breadcrumb">
      {items.map(({ path, name }) => <Link key={path} to={`/${path}`}>{name}</Link>)}
    </nav>
  )
}

export function useTitle(title: string | null) {
  useEffect(() => {
    if (title) document.title = `${title} · Electeds`
  }, [title])
}

export const Loading = () => <p className="muted">Loading…</p>

/** A failed query: 404s say `what` wasn't found. */
export function Failed({ error, what }: { error: Error, what: string }) {
  const missing = error instanceof HttpError && error.status === 404
  return missing ? <NotFound what={what} /> : <p className="error">Couldn’t load this: {error.message}</p>
}

export function NotFound({ what }: { what: string }) {
  useTitle('Not found')
  return (
    <section>
      <h1>Not found</h1>
      <p>There’s no {what} at this address. <Link to="/">Start from the map</Link>, or search.</p>
    </section>
  )
}

export const Section = ({ title, aside, children }: { title: ReactNode, aside?: ReactNode, children: ReactNode }) => (
  <section>
    <div className="section-head"><h2>{title}</h2>{aside}</div>
    {children}
  </section>
)
