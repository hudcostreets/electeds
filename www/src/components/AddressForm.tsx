/** Address box with suggestions, and "use my location"; both go to `/find?ll=<lat>,<lon>`. */
import { FloatingPortal, autoUpdate, flip, offset, size, useDismiss, useFloating, useInteractions, useListNavigation, useRole } from '@floating-ui/react'
import { useQuery } from '@tanstack/react-query'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { find, suggest, type Place, type Suggestion } from '../lib/geocode'

/** Kept in the browser's history entry, not the URL: what was looked up, and how exact it is (m). */
export interface FoundState { label?: string, accuracy?: number }

const MIN_CHARS = 5

function useDebounced<T>(value: T, ms: number): T {
  const [v, setV] = useState(value)
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms)
    return () => clearTimeout(t)
  }, [value, ms])
  return v
}

const LOCATION_ERRORS: Record<number, string> = {
  1: 'Your browser didn’t share your location. You can type an address instead.',
  2: 'Your device couldn’t work out where it is. You can type an address instead.',
  3: 'Finding your location took too long. Try again, or type an address.',
}

export function AddressForm() {
  const navigate = useNavigate()
  const [text, setText] = useState('')
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState<number | null>(null)
  const [busy, setBusy] = useState<'address' | 'location' | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [choices, setChoices] = useState<Place[]>([])
  const query = useDebounced(text.trim(), 200)
  const { data: suggestions = [] } = useQuery({
    queryKey: ['suggest', query],
    queryFn: ({ signal }) => suggest(query, signal),
    enabled: open && query.length >= MIN_CHARS,
    placeholderData: prev => prev,
    retry: false,
  })
  const listed = text.trim().length >= MIN_CHARS ? suggestions : []

  const items = useRef<(HTMLElement | null)[]>([])
  const { refs, floatingStyles, context } = useFloating<HTMLInputElement>({
    open: open && listed.length > 0,
    onOpenChange: setOpen,
    placement: 'bottom-start',
    whileElementsMounted: autoUpdate,
    middleware: [offset(4), flip(), size({
      apply: ({ rects, elements }) => { elements.floating.style.width = `${rects.reference.width}px` },
    })],
  })
  const { getReferenceProps, getFloatingProps, getItemProps } = useInteractions([
    useRole(context, { role: 'listbox' }), useDismiss(context),
    useListNavigation(context, { listRef: items, activeIndex: active, onNavigate: setActive, virtual: true, loop: true }),
  ])

  const go = ({ lat, lon }: Pick<Place, 'lat' | 'lon'>, state: FoundState) => {
    setChoices([])
    navigate(`/find?ll=${lat.toFixed(5)},${lon.toFixed(5)}`, { state })
  }
  const reset = () => {
    setOpen(false)
    setActive(null)
    setError(null)
    setChoices([])
  }
  const lookUp = async (s: Pick<Suggestion, 'text'> & Partial<Suggestion>) => {
    reset()
    setText(s.text)
    setBusy('address')
    try {
      const places = await find(s.text, s.magicKey)
      if (places.length === 1) go(places[0], { label: places[0].address })
      else if (places.length) setChoices(places)
      else setError('No match for that. Use a New Jersey street address with its number and town, like “280 Grove St, Jersey City”.')
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(null)
    }
  }
  const submit = (e: FormEvent) => {
    e.preventDefault()
    const picked = open && active !== null ? listed[active] : undefined
    if (picked ?? text.trim()) lookUp(picked ?? { text: text.trim() })
  }
  const useLocation = () => {
    reset()
    setBusy('location')
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        setBusy(null)
        go({ lat: coords.latitude, lon: coords.longitude }, { label: 'Your location', accuracy: coords.accuracy })
      },
      e => {
        setBusy(null)
        setError(LOCATION_ERRORS[e.code] ?? e.message)
      },
      { enableHighAccuracy: true, timeout: 15e3, maximumAge: 60e3 },
    )
  }

  return (
    <form className="address" onSubmit={submit} role="search">
      <div className="row">
        <input
          ref={refs.setReference}
          type="text"
          value={text}
          aria-label="Street address and town"
          placeholder="Street address and town"
          autoComplete="off"
          data-1p-ignore  // 1Password’s menu would cover the suggestions
          {...getReferenceProps({
            onChange: e => {
              setText((e.target as HTMLInputElement).value)
              setOpen(true)
              setActive(null)
            },
          })}
        />
        <button type="submit" className="primary" disabled={busy !== null}>{busy === 'address' ? 'Looking…' : 'Look up'}</button>
        <button type="button" onClick={useLocation} disabled={busy !== null}>{busy === 'location' ? 'Locating…' : 'Use my location'}</button>
      </div>
      {open && listed.length > 0 && (
        <FloatingPortal>
          <ul ref={refs.setFloating} className="suggestions" style={floatingStyles} {...getFloatingProps()}>
            {listed.map((s, i) => (
              <li
                key={s.magicKey}
                ref={el => { items.current[i] = el }}
                role="option"
                aria-selected={i === active}
                {...getItemProps({ onClick: () => lookUp(s) })}
              >
                {s.text}
              </li>
            ))}
          </ul>
        </FloatingPortal>
      )}
      {error && <p className="error" role="alert">{error}</p>}
      {choices.length > 0 && (
        <div>
          <p>Which one?</p>
          <ul className="choices">
            {choices.map(p => <li key={`${p.lat},${p.lon}`}><button type="button" onClick={() => go(p, { label: p.address })}>{p.address}</button></li>)}
          </ul>
        </div>
      )}
    </form>
  )
}
