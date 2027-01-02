/**
 * A locator map: outlines you can hover and click through, no basemap. An area a row on the page points at (see
 * `lib/hover`) lights up if it's on the map, or is drawn over it: filled where it meets the frame, outlined beyond,
 * among the outlines of its siblings.
 */
import { FloatingPortal, flip, offset, shift, useFloating } from '@floating-ui/react'
import { useId, useMemo, useState, type PointerEvent, type ReactNode } from 'react'
import { useNavigate } from 'react-router-dom'
import { sameMap } from '../../../src/areas'
import { around, bounds, pathD, projector, type Shape } from '../../../src/og/shapes'
import { useAreas, useShapes } from '../lib/api'
import { useHovered } from '../lib/hover'

export interface MapArea {
  id: string
  name: string
  path: string
  /** Set for an earlier map's districts, whose outlines are loaded only when one is shown. */
  end_date?: string | null
  /** Extra tooltip lines, e.g. who represents it. */
  detail?: ReactNode
}

const W = 420
const H = 460

interface Props {
  /** Clickable. */
  areas: MapArea[]
  /** Outlined; sets the extent. */
  frame: string
  /** The one highlighted. */
  focus?: string
  /** Zoom in on `focus` if it's small. */
  zoom?: boolean
  pin?: { lat: number, lon: number }
}

const BOX = { x: 6, y: 6, w: W - 12, h: H - 12 }
/** The share of a zoomed map's width or height its focus takes up. */
const ZOOM = 0.25

export function AreaMap({ areas, frame, focus, zoom = false, pin }: Props) {
  const pointed = useHovered()
  const { data: index } = useAreas()
  const hot = pointed ? index?.areas.find(a => a.id === pointed) : undefined
  const { data: shapes } = useShapes(areas.some(a => a.end_date) || !!hot?.end_date)
  const clip = `frame${useId().replace(/\W/g, '')}`
  const navigate = useNavigate()
  const [hover, setHover] = useState<MapArea | null>(null)
  const { refs, floatingStyles } = useFloating({ placement: 'top', middleware: [offset(12), flip(), shift({ padding: 8 })] })

  const drawn = useMemo(() => {
    const outer = shapes?.get(frame)
    if (!shapes || !outer) return null
    const center = zoom && focus ? shapes.get(focus) : undefined
    const whole = bounds(outer)
    const extent = center ? around(bounds(center), whole, ZOOM, BOX) : whole
    const project = projector(extent, BOX)
    return {
      project,
      zoomed: extent !== whole,
      outer: pathD(outer, project),
      areas: areas.flatMap(a => {
        const s: Shape | undefined = shapes.get(a.id)
        return s ? [{ ...a, d: pathD(s, project) }] : []
      }),
    }
  }, [shapes, areas, frame, focus, zoom])

  const overlay = useMemo(() => {
    if (!drawn || !shapes || !index || !hot || drawn.areas.some(a => a.id === hot.id)) return null
    const d = (id: string) => {
      const s = shapes.get(id)
      return s ? [pathD(s, drawn.project)] : []
    }
    const [own] = d(hot.id)
    return own ? { d: own, siblings: index.areas.filter(a => a.id !== hot.id && sameMap(a, hot)).flatMap(a => d(a.id)) } : null
  }, [drawn, shapes, index, hot])

  if (!drawn) return null
  const lit = drawn.areas.some(a => a.id === hot?.id)
  // Under an earlier map's district, the one this map highlights is outlined on top, to compare the two.
  const was = overlay && focus ? drawn.areas.find(a => a.id === focus) : undefined
  const track = (a: MapArea) => ({ clientX: x, clientY: y, pointerType }: PointerEvent) => {
    if (pointerType === 'touch') return  // a tap opens the page
    setHover(a)
    refs.setPositionReference({ getBoundingClientRect: () => ({ x, y, left: x, right: x, top: y, bottom: y, width: 0, height: 0 }) })
  }
  return (
    <figure className="area-map">
      <svg
        className={[drawn.zoomed && 'zoomed', lit && 'pointing', overlay && 'overlaid'].filter(Boolean).join(' ') || undefined}
        viewBox={`0 0 ${W} ${H}`}
        onPointerLeave={() => setHover(null)}
      >
        <defs><clipPath id={clip}><path d={drawn.outer} /></clipPath></defs>
        <path className="outer" d={drawn.outer} />
        {drawn.areas.map(a => (
          <a
            key={a.id}
            href={`/${a.path}`}
            aria-label={a.name}
            onClick={e => {
              if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
              e.preventDefault()
              navigate(`/${a.path}`)
            }}
            onPointerMove={track(a)}
            onPointerLeave={() => setHover(null)}
          >
            <path className={['area', a.id === focus && 'focus', a.id === hot?.id && 'hot'].filter(Boolean).join(' ')} d={a.d} />
          </a>
        ))}
        {overlay && (
          <g className="pointed">
            {overlay.siblings.map(d => <path key={d} className="sibling" d={d} />)}
            <path className="hot-fill" d={overlay.d} clipPath={`url(#${clip})`} />
            <path className="hot-edge" d={overlay.d} />
            {was && <path className="was-focus" d={was.d} />}
          </g>
        )}
        {pin && <Pin at={drawn.project([pin.lon, pin.lat])} />}
      </svg>
      {hot && (lit || overlay) && (
        <figcaption className="pointed-caption">
          {overlay
            ? <>Filled: <strong>{hot.name}</strong>, its map’s other districts dashed.{was && <> Outlined: {was.name}.</>}</>
            : <strong>{hot.name}</strong>}
        </figcaption>
      )}
      {hover && (
        <FloatingPortal>
          <div ref={refs.setFloating} className="tooltip" style={floatingStyles}>
            <strong>{hover.name}</strong>
            {hover.detail}
          </div>
        </FloatingPortal>
      )}
    </figure>
  )
}

/** A teardrop whose point is the spot. */
const Pin = ({ at: [x, y] }: { at: [number, number] }) => (
  <g className="pin" transform={`translate(${x} ${y})`}>
    <path d="M0 0C-3-9-10-13-10-21a10 10 0 0 1 20 0C10-13 3-9 0 0Z" />
    <circle cy="-21" r="3.5" />
  </g>
)
