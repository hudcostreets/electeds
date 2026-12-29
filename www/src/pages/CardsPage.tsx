/** Preview cards (`/og/…png`) for a few kinds of page, in each layout being tried out, side by side. */
import { useState } from 'react'
import { stringParam, useUrlState } from 'use-prms'
import { VARIANTS, type Variant } from '../../../src/og/variants'
import { useTitle } from '../components/bits'

const SAMPLES: [string, string][] = [
  ['Hudson County', 'nj/hudson'],
  ['Jersey City', 'nj/hudson/jersey-city'],
  ['Jersey City Ward E', 'nj/hudson/jersey-city/ward-e'],
  ['Hudson County Commissioner District 3', 'nj/hudson/commissioner-district-3'],
  ['Legislative District 33', 'nj/legislative-district-33'],
  ['Congressional District 8', 'nj/congressional-district-8'],
  ['New Jersey', 'nj'],
  ['M. Teresa Ruiz', 'people/m-teresa-ruiz'],
  ['Craig Guy (no photo)', 'people/craig-guy'],
  ['Home', 'home'],
]

const ABOUT: Record<Variant, string> = {
  classic: 'As now',
  faces: 'Photos, two columns of names',
  inset: 'Close up, with its parts; where it is, in a corner',
  both: 'Photos and the close-up',
}

export default function CardsPage() {
  useTitle('Preview cards')
  const [path, setPath] = useUrlState('path', stringParam())
  const [draft, setDraft] = useState(path ?? '')
  const rows: [string, string][] = path ? [[path, path], ...SAMPLES] : SAMPLES
  return (
    <section className="cards-page">
      <h1>Preview cards</h1>
      <p className="lede">
        The image a link to a page shows when it’s shared, in each layout being tried out. Each opens full size; add <code>?v=</code> and
        a layout to any card’s address to see it in that one.
      </p>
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
      {rows.map(([label, card]) => (
        <section key={card} className="card-set">
          <h2>{label} <code className="muted">{card}</code></h2>
          <div className="card-grid">
            {VARIANTS.map(v => {
              const src = `/og/${card}.png${v === 'classic' ? '' : `?v=${v}`}`
              return (
                <figure key={v}>
                  <a href={src} target="_blank" rel="noreferrer">
                    <img src={src} alt={`${label}, ${v}`} loading="lazy" width={1200} height={630} />
                  </a>
                  <figcaption><code>{v}</code> <span className="muted">{ABOUT[v]}</span></figcaption>
                </figure>
              )
            })}
          </div>
        </section>
      ))}
    </section>
  )
}
