/** Small shared pieces. */
import { Component, useEffect, type ErrorInfo, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { SITE_NAME } from '../../../src/site'
import { HttpError } from '../lib/api'
import { Tooltip } from 'tk-tooltip'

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
    if (title) document.title = `${title} · ${SITE_NAME}`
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

/**
 * A page that throws while rendering shows what went wrong, under the site's header, instead of a blank window. A new
 * `resetKey` (the URL) clears it, without remounting a page that didn't fail.
 */
export class PageErrorBoundary extends Component<{ resetKey: string, children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null }

  static getDerivedStateFromError(error: Error) {
    return { error }
  }

  componentDidUpdate(prev: { resetKey: string }) {
    if (this.state.error && prev.resetKey !== this.props.resetKey) this.setState({ error: null })
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error(error, info.componentStack)
  }

  render() {
    const { error } = this.state
    if (!error) return this.props.children
    return (
      <section>
        <h1>Something went wrong</h1>
        <p className="error">This page hit an error: {error.message}</p>
        <p><Link to="/">Start from the map</Link>, or search.</p>
      </section>
    )
  }
}
