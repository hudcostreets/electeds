/** Preview cards (`/og/…png`) for a few kinds of page, side by side. */
import { useState } from 'react'
import { stringParam, useUrlState } from 'use-prms'
import { useTitle } from '../components/bits'

const SAMPLES: [string, string][] = [
  ['Hudson County', 'nj/hudson'],
  ['Jersey City', 'nj/hudson/jersey-city'],
  ['Jersey City Ward E', 'nj/hudson/jersey-city/ward-e'],
  ['Hudson County Commissioner District 3', 'nj/hudson/commissioner-district-3'],
  ['Legislative District 33', 'nj/legislative-district-33'],
  ['Congressional District 8', 'nj/congressional-district-8'],
  ['New Jersey', 'nj'],
  ['Brian P. Stack: a town and a district', 'people/brian-p-stack'],
  ['Tiffanie Fisher: a ward', 'people/tiffanie-fisher'],
  ['Frank Pallone Jr.: one seat, several maps', 'people/frank-pallone-jr'],
  ['Cory A. Booker: statewide', 'people/cory-a-booker'],
  ['Craig Guy: no photo', 'people/craig-guy'],
  ['Home', 'home'],
]

export default function CardsPage() {
  useTitle('Preview cards')
  const [path, setPath] = useUrlState('path', stringParam())
  const [draft, setDraft] = useState(path ?? '')
  const rows: [string, string][] = path ? [[path, path], ...SAMPLES] : SAMPLES
  return (
    <section className="cards-page">
      <h1>Preview cards</h1>
      <p className="lede">The image a link to a page shows when it’s shared. Each opens full size.</p>
      <form
        className="card-path"
        onSubmit={e => {
          e.preventDefault()
          setPath(draft.replace(/^\/+|\/+$|^https?:\/\/[^/]+\/?/g, '') || undefined)
        }}
      >
        <input value={draft} onChange={e => setDraft(e.target.value)} placeholder="Another page: nj/hudson/hoboken, people/…" aria-label="Page path" />
        <button type="submit">Show</button>
      </form>
      <div className="card-set card-grid">
        {rows.map(([label, card]) => {
          const src = `/og/${card}.png`
          return (
            <figure key={card}>
              <a href={src} target="_blank" rel="noreferrer">
                <img src={src} alt={label} loading="lazy" width={1200} height={630} />
              </a>
              <figcaption>{label} <a className="muted" href={card === 'home' ? '/' : `/${card}`}><code>/{card === 'home' ? '' : card}</code></a></figcaption>
            </figure>
          )
        })}
      </div>
    </section>
  )
}
