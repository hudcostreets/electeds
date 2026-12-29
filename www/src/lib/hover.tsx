/** The area a row on the page points at (by hover or keyboard focus), for the page's map to show. */
import { createContext, useContext, useEffect, useMemo, useState, type FocusEvent, type PointerEvent, type ReactNode } from 'react'
import { useLocation } from 'react-router-dom'

const Hovered = createContext<string | null>(null)
const SetHovered = createContext<(id: string | null) => void>(() => {})

export function HoverProvider({ children }: { children: ReactNode }) {
  const [hovered, setHovered] = useState<string | null>(null)
  // A row clicked through to its page goes without a pointerleave.
  const { pathname } = useLocation()
  useEffect(() => setHovered(null), [pathname])
  return (
    <SetHovered.Provider value={setHovered}>
      <Hovered.Provider value={hovered}>{children}</Hovered.Provider>
    </SetHovered.Provider>
  )
}

/** The area pointed at, if any. */
export const useHovered = () => useContext(Hovered)

/** Handlers for an element that stands for area `id`. Touch is left out: a tap follows the row's link. */
export function useHover(id: string): {
  onPointerEnter: (e: PointerEvent) => void
  onPointerLeave: (e: PointerEvent) => void
  onFocus: () => void
  onBlur: (e: FocusEvent) => void
} {
  const set = useContext(SetHovered)
  return useMemo(() => ({
    onPointerEnter: (e: PointerEvent) => { if (e.pointerType !== 'touch') set(id) },
    onPointerLeave: (e: PointerEvent) => { if (e.pointerType !== 'touch') set(null) },
    onFocus: () => set(id),
    onBlur: (e: FocusEvent) => { if (!e.currentTarget.contains(e.relatedTarget)) set(null) },
  }), [set, id])
}

/** A list item (or inline span, or table row) standing for area `area`. */
export function Points({ area, as: Tag = 'li', className, children }: {
  area: string
  as?: 'li' | 'span' | 'tr'
  className?: string
  children: ReactNode
}) {
  return <Tag className={className} {...useHover(area)}>{children}</Tag>
}
