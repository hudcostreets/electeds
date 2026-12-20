/** A locator map: outlines you can hover and click through, no basemap. */
import { FloatingPortal, flip, offset, shift, useFloating } from '@floating-ui/react'
import { useMemo, useState, type PointerEvent, type ReactNode } from 'react'
import { useNavigate } from 'react-router-dom'
import { pathD, projector, type Shape } from '../../../src/og/shapes'
import { useShapes } from '../lib/api'

export interface MapArea {
  id: string
  name: string
  path: string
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
  pin?: { lat: number, lon: number }
}

export function AreaMap({ areas, frame, focus, pin }: Props) {
  const { data: shapes } = useShapes()
  const navigate = useNavigate()
  const [hover, setHover] = useState<MapArea | null>(null)
  const { refs, floatingStyles } = useFloating({ placement: 'top', middleware: [offset(12), flip(), shift({ padding: 8 })] })

  const drawn = useMemo(() => {
    const outer = shapes?.get(frame)
    if (!shapes || !outer) return null
    const project = projector([outer], { x: 6, y: 6, w: W - 12, h: H - 12 })
    return {
      project,
      outer: pathD(outer, project),
      areas: areas.flatMap(a => {
        const s: Shape | undefined = shapes.get(a.id)
        return s ? [{ ...a, d: pathD(s, project) }] : []
      }),
    }
  }, [shapes, areas, frame])

  if (!drawn) return null
  const track = (a: MapArea) => ({ clientX: x, clientY: y, pointerType }: PointerEvent) => {
    if (pointerType === 'touch') return  // a tap opens the page
    setHover(a)
    refs.setPositionReference({ getBoundingClientRect: () => ({ x, y, left: x, right: x, top: y, bottom: y, width: 0, height: 0 }) })
  }
  return (
    <figure className="area-map">
      <svg viewBox={`0 0 ${W} ${H}`} onPointerLeave={() => setHover(null)}>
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
            <path className={a.id === focus ? 'area focus' : 'area'} d={a.d} />
          </a>
        ))}
        {pin && <Pin at={drawn.project([pin.lon, pin.lat])} />}
      </svg>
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
